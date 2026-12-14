"""Server rule tests with a minimal Frappe adapter. Not a substitute for Bench tests."""
import copy
import importlib
import sys
import types
import unittest
from datetime import date, timedelta
from unittest.mock import MagicMock, patch


class Doc(dict):
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        if name in self:
            return self[name]
        return None

    __setattr__ = dict.__setitem__

    def set(self, key, value):
        self[key] = value

    def precision(self, field):
        return 2

    def check_permission(self, *args):
        pass


def fail(message, *args, **kwargs):
    raise ValueError(message)


def getdate(value):
    return value if isinstance(value, date) else date.fromisoformat(str(value))


class BillingRuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import json
        cls.frappe = types.ModuleType('frappe')
        cls.frappe.whitelist = lambda **kwargs: lambda fn: fn
        cls.frappe.throw = fail
        cls.frappe.parse_json = json.loads
        cls.frappe.db = MagicMock()
        cls.frappe.get_cached_value = MagicMock(return_value='IDR')
        cls.utils = types.ModuleType('frappe.utils')
        cls.utils.getdate = getdate
        cls.utils.add_days = lambda value, days: getdate(value) + timedelta(days=int(days))
        cls.utils.nowdate = lambda: '2026-09-11'
        cls.utils.now_datetime = lambda: '2026-09-11 12:00:00'
        cls.modules = patch.dict(sys.modules, {'frappe': cls.frappe, 'frappe.utils': cls.utils})
        cls.modules.start()
        cls.billing = importlib.import_module('project_billing.billing')
        cls.events = importlib.import_module('project_billing.events')

    @classmethod
    def tearDownClass(cls):
        for name in ('project_billing.billing', 'project_billing.events'):
            sys.modules.pop(name, None)
        cls.modules.stop()

    def setUp(self):
        self.frappe.get_cached_value.reset_mock(side_effect=True, return_value=True)
        self.frappe.get_cached_value.return_value = 'IDR'
        self.order = Doc(name='SO1', company='C', customer='CUSTOMER', currency='IDR',
                         conversion_rate=1, docstatus=1, status='To Deliver and Bill',
                         custom_pb_enabled=1, grand_total=11100, rounded_total=0, disable_rounded_total=1)
        self.order['items'] = [Doc(name='ROW1', item_code='GOODS', item_name='Goods', qty=10, uom='Nos', rate=1000, amount=10000)]
        self.order.taxes = [Doc(charge_type='On Net Total', account_head='VAT', rate=11, tax_amount=1100)]
        self.order.custom_pb_terms = [Doc(term_code='DP', label='DP', invoice_portion=50, credit_days=7), Doc(term_code='FINAL', label='Final', invoice_portion=50, credit_days=7)]
        # dict.items shadows Document.items, so use a non-dict wrapper for documents.
        self.order = Wrap(self.order)
        self.invoice = Wrap(Doc(name='SI1', custom_pb_sales_order='SO1', custom_pb_term_code='DP',
            customer='CUSTOMER', company='C', currency='IDR', conversion_rate=1,
            posting_date='2026-09-11', due_date='2026-09-18', grand_total=5550,
            rounded_total=0, disable_rounded_total=1, payment_terms_template=None,
            items=[Wrap(Doc(item_code='BILL', qty=1, rate=5000, amount=5000, conversion_factor=1,
                            sales_order='SO1', so_detail='ROW1', uom='Nos', stock_uom='Nos'))],
            taxes=copy.deepcopy(self.order.taxes),
            payment_schedule=[Doc(invoice_portion=100, due_date='2026-09-18')]))
        self.order.items = [Wrap(row) for row in self.order.items]

    def validate(self):
        with patch.object(self.billing, 'lock_order', return_value=self.order), \
             patch.object(self.billing, 'live_invoice', return_value=None), \
             patch.object(self.billing, 'settings', return_value=Doc(billing_item='BILL')), \
             patch.object(self.frappe, 'get_cached_value', side_effect=lambda dt, *args: 'IDR' if dt == 'Company' else 'Nos'):
            self.billing.validate_installment(self.invoice)

    def test_valid_installment_with_tax_and_full_contract_reference(self):
        self.validate()
        row = self.invoice.custom_pb_contract_items[0]
        self.assertEqual(row['qty'], 10)
        self.assertEqual(row['rate'], 1000)
        self.assertEqual(self.invoice.custom_pb_target_total, 5550)

    def add_free_item(self):
        self.order.items.append(Wrap(Doc(name='FREE', item_code='FREE-GOODS',
            item_name='Included goods', description='Included in contract', qty=2,
            uom='Nos', rate=0, amount=0)))
        self.invoice.items.append(Wrap(Doc(item_code='BILL', qty=1, rate=0, amount=0,
            conversion_factor=1, sales_order='SO1', so_detail='FREE', uom='Nos', stock_uom='Nos')))

    def test_free_contract_item_keeps_reference_and_snapshot(self):
        self.add_free_item()
        self.validate()
        self.assertEqual(len(self.invoice.custom_pb_contract_items), 2)
        self.assertEqual(self.invoice.custom_pb_contract_items[1]['amount'], 0)
        self.assertEqual(self.invoice.custom_pb_contract_items[1]['qty'], 2)
        self.assertEqual(self.invoice.custom_pb_target_total, 5550)

    def test_free_item_cannot_be_removed_or_billed(self):
        self.add_free_item()
        self.invoice.items[-1].rate = 100
        with self.assertRaisesRegex(ValueError, 'amounts'):
            self.validate()
        self.invoice.items.pop()
        with self.assertRaisesRegex(ValueError, 'missing'):
            self.validate()

    def test_negative_amount_and_nonpositive_quantity_still_rejected(self):
        self.add_free_item()
        for amount, qty in [(-1, 2), (0, 0), (0, -1)]:
            with self.subTest(amount=amount, qty=qty):
                self.order.items[-1].amount = amount
                self.order.items[-1].qty = qty
                with self.assertRaisesRegex(ValueError, 'positive quantity.*non-negative amount'):
                    self.billing.check_supported(self.order)

    def test_zero_contract_total_still_rejected(self):
        self.order.grand_total = 0
        with self.assertRaisesRegex(ValueError, 'positive contract total'):
            self.billing.check_supported(self.order)

    def test_build_zero_item_for_each_term_but_reject_positive_rounding_to_zero(self):
        self.add_free_item()
        self.order.custom_pb_terms = [Doc(term_code=code, label=code, invoice_portion=portion)
            for code, portion in [('DP', 50), ('PROGRESS', 30), ('FINAL', 20)]]
        for code, expected in [('DP', 5000), ('PROGRESS', 3000), ('FINAL', 2000)]:
            with self.subTest(code=code):
                invoice = MagicMock()
                invoice.append.side_effect = lambda field, value: Wrap(value)
                with patch.object(self.billing, 'settings', return_value=Doc(billing_item='BILL')), \
                     patch.object(self.billing, 'copy_dimensions'), \
                     patch.object(self.frappe, 'get_doc', create=True, return_value=Doc(name='BILL', item_name='Term', stock_uom='Nos')), \
                     patch.object(self.frappe, 'new_doc', create=True, return_value=invoice):
                    self.billing.build_invoice(self.order, code, '2026-09-11')
                    rows = [c.args[1] for c in invoice.append.call_args_list if c.args[0] == 'items']
                    self.assertEqual([r['rate'] for r in rows], [expected, 0])
                    self.assertEqual([r['so_detail'] for r in rows], ['ROW1', 'FREE'])
                    self.order.items[-1].amount = 0.001
                    with self.assertRaisesRegex(ValueError, 'rounds to zero'):
                        self.billing.build_invoice(self.order, code, '2026-09-11')
                    self.order.items[-1].amount = 0

    def test_invoice_quantity_tampering(self):
        self.invoice.items[0].qty = 0.5
        with self.assertRaisesRegex(ValueError, 'one unit'):
            self.validate()

    def test_series_options_and_company_suggestion(self):
        field = Doc(options='\nACC-SINV-.YYYY.-\nJSI-INV-.YYYY.-\nGGT-INV-.YYYY.-\nJSI-INV-.YYYY.-',
                    default='ACC-SINV-.YYYY.-')
        meta = MagicMock()
        meta.get_field.return_value = field
        with patch.object(self.frappe, 'get_meta', create=True, return_value=meta):
            for abbr in ['JSI', 'GGT']:
                self.frappe.get_cached_value.return_value = abbr
                result = self.billing.invoice_series_options(self.order)
                self.assertEqual(result['default'], abbr + '-INV-.YYYY.-')
                self.assertEqual(len(result['options']), 3)
            field.options += '\nGGT-OTHER-.YYYY.-'
            self.assertEqual(self.billing.invoice_series_options(self.order)['default'], '')

    def test_company_tokens_return_exclusion_and_native_manual_selection(self):
        jsi = 'JSI-INV-.YYYY.-.MM.-.#####'
        ggt = 'SINV/GGT/.YY./.M./.#####'
        options = [jsi, 'JSI-INV-RET-.YYYY.-.MM.-.#####', ggt, 'RET/SINV/GGT/.YY./.M./.#####']
        field = Doc(options='\n' + '\n'.join(options), default='')
        meta = MagicMock()
        meta.get_field.return_value = field
        with patch.object(self.frappe, 'get_meta', create=True, return_value=meta):
            for abbr, expected in [('JSI', jsi), ('GGT', ggt), ('OTHER', '')]:
                self.frappe.get_cached_value.return_value = abbr
                result = self.billing.invoice_series_options(self.order)
                self.assertEqual(result['default'], expected)
                self.assertEqual(result['options'], options)  # Manual choices retained, including RET.
            self.frappe.get_cached_value.return_value = 'GGT'
            for candidate in ['SINV/GGTPLUS/.YY.-', 'RET/SINV/GGT/.YY.-', 'SINV/GGT/RET/.YY.-']:
                field.options = candidate
                self.assertEqual(self.billing.invoice_series_options(self.order)['default'], '')
            field.options = 'sinv_ggt_test_.YYYY.-'
            self.assertEqual(self.billing.invoice_series_options(self.order)['default'], field.options)

    def test_create_series_validation_assignment_and_existing_invoice(self):
        invoice = MagicMock(name='draft')
        invoice.name = 'JSI-INV-2026-00001'
        with patch.object(self.frappe, 'get_doc', create=True, return_value=invoice), \
             patch.object(self.frappe, 'has_permission', create=True), \
             patch.object(self.billing, 'lock_order', return_value=self.order), \
             patch.object(self.billing, 'check_order'), \
             patch.object(self.billing, 'invoice_series_options', return_value={'options': ['JSI-INV-.YYYY.-']}), \
             patch.object(self.billing, 'build_invoice', return_value=invoice) as build, \
             patch.object(self.billing, 'live_invoice', return_value=None) as live:
            for value in ['', 'UNREGISTERED-', {'unexpected': 'value'}]:
                with self.assertRaisesRegex(ValueError, 'registered Sales Invoice series'):
                    self.billing.create_invoice('SO1', 'DP', naming_series=value)
            build.assert_not_called()
            result = self.billing.create_invoice('SO1', 'DP', naming_series='JSI-INV-.YYYY.-')
            self.assertEqual(result, invoice.name)
            self.assertEqual(invoice.naming_series, 'JSI-INV-.YYYY.-')
            invoice.insert.assert_called_once()
            invoice.reset_mock()
            live.return_value = 'EXISTING'
            self.assertEqual(self.billing.create_invoice('SO1', 'DP', naming_series='OTHER'), 'EXISTING')
            invoice.insert.assert_not_called()
            live.return_value = None
            invoice.naming_series = 'NATIVE-DEFAULT'
            self.billing.create_invoice('SO1', 'DP')
            self.assertEqual(invoice.naming_series, 'NATIVE-DEFAULT')

    def test_series_endpoint_checks_permissions(self):
        order = MagicMock()
        with patch.object(self.frappe, 'get_doc', create=True, return_value=order), \
             patch.object(self.frappe, 'has_permission', create=True, side_effect=PermissionError), \
             patch.object(self.billing, 'invoice_series_options') as options:
            with self.assertRaises(PermissionError):
                self.billing.get_invoice_series('SO1')
            order.check_permission.assert_called_once_with('read')
            options.assert_not_called()

    def test_invoice_price_tampering(self):
        self.invoice.items[0].rate = 1
        with self.assertRaisesRegex(ValueError, 'amounts'):
            self.validate()

    def test_missing_contract_row(self):
        self.invoice.items = []
        with self.assertRaisesRegex(ValueError, 'missing'):
            self.validate()

    def test_wrong_customer(self):
        self.invoice.customer = 'OTHER'
        with self.assertRaisesRegex(ValueError, 'customer'):
            self.validate()

    def test_due_date_is_from_invoice(self):
        self.invoice.due_date = '2026-09-19'
        with self.assertRaisesRegex(ValueError, 'Due date'):
            self.validate()

    def test_tax_override_rejected(self):
        self.invoice.taxes[0].rate = 12
        with self.assertRaisesRegex(ValueError, 'tax configuration'):
            self.validate()

    def test_wrong_grand_total_rejected(self):
        self.invoice.grand_total = 5600
        with self.assertRaisesRegex(ValueError, 'rounding'):
            self.validate()

    def test_return_rejected(self):
        self.invoice.is_return = 1
        with self.assertRaisesRegex(ValueError, 'Returns'):
            self.validate()

    def test_stock_update_rejected(self):
        self.invoice.update_stock = 1
        with self.assertRaisesRegex(ValueError, 'stock'):
            self.validate()

    def test_multiple_payment_terms_rejected(self):
        self.invoice.payment_schedule *= 2
        with self.assertRaisesRegex(ValueError, 'one payment schedule'):
            self.validate()

    def test_closed_order_rejected(self):
        self.order.status = 'Closed'
        with self.assertRaisesRegex(ValueError, 'closed'):
            self.validate()

    def test_multicurrency_order_rejected(self):
        self.order.currency = 'USD'
        with self.assertRaisesRegex(ValueError, 'company currency'):
            self.billing.check_supported(self.order)

    def test_duplicate_current_read_is_locked_and_parameterized(self):
        self.frappe.db.sql.return_value = [('SI-existing',)]
        self.assertEqual(self.billing.live_invoice('SO1', 'DP'), 'SI-existing')
        query, values = self.frappe.db.sql.call_args.args
        self.assertIn('for update', query)
        self.assertEqual(values, ('SO1', 'DP', ''))

    def test_order_schedule_cleared_only_for_opt_in_orders(self):
        self.order.payment_schedule = [Doc(due_date='2026-09-11')]
        self.events.prepare_order(self.order)
        self.assertEqual(self.order.payment_schedule, [])
        self.order.custom_pb_enabled = 0
        self.order.payment_schedule = [Doc(due_date='2026-09-11')]
        self.events.prepare_order(self.order)
        self.assertEqual(len(self.order.payment_schedule), 1)


class Wrap:
    def __init__(self, values):
        self.__dict__.update(values)

    def get(self, key, default=None):
        return self.__dict__.get(key, default)

    def __getattr__(self, name):
        return None

    def set(self, key, value):
        setattr(self, key, value)

    def precision(self, field):
        return 2

    def check_permission(self, *args):
        pass
