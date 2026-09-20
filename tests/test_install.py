"""Install/upgrade print-format preservation, without a live Frappe database."""
import copy
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

from project_billing import hooks


class InstallPrintCompatibilityTests(unittest.TestCase):
    def run_setup(self, formats, fresh=False):
        before = copy.deepcopy(formats)
        frappe = types.ModuleType("frappe")
        frappe.__version__ = "15.121.0"
        frappe.get_hooks = MagicMock(return_value={})
        frappe.cache = MagicMock()
        frappe.setup_module_map = MagicMock()
        frappe.reload_doc = MagicMock()
        frappe.db = MagicMock()

        def exists(doctype, name):
            # Print Format lookups are also forbidden: a company's existing
            # format name/module must not become an installation prerequisite.
            self.assertEqual(doctype, "DocType")
            return not fresh

        frappe.db.exists.side_effect = exists
        frappe.get_doc = MagicMock(side_effect=AssertionError("Setup must not write Print Formats"))
        frappe.delete_doc = MagicMock(side_effect=AssertionError("Setup must not delete site formats"))
        create_fields = MagicMock()
        custom_fields = types.ModuleType("frappe.custom.doctype.custom_field.custom_field")
        custom_fields.create_custom_fields = create_fields
        modules = {
            "frappe": frappe,
            "erpnext": types.SimpleNamespace(__version__="15.121.3"),
            "frappe.custom.doctype.custom_field.custom_field": custom_fields,
        }
        path = Path(__file__).resolve().parents[1] / "project_billing" / "install.py"
        spec = importlib.util.spec_from_file_location("test_install_target", path)
        installer = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, modules):
            spec.loader.exec_module(installer)
            # Exercise both lifecycle registrations plus a repeated migration.
            for hook in (hooks.after_install, hooks.after_migrate, hooks.after_migrate):
                module, function = hook.rsplit(".", 1)
                self.assertEqual(module, "project_billing.install")
                getattr(installer, function)()

        self.assertEqual(formats, before)
        frappe.get_doc.assert_not_called()
        frappe.delete_doc.assert_not_called()
        frappe.db.set_value.assert_not_called()
        self.assertEqual(create_fields.call_count, 3)
        for args, kwargs in create_fields.call_args_list:
            self.assertEqual(set(args[0]), {"Sales Order", "Sales Invoice"})
            self.assertTrue(kwargs["update"])
        self.assertEqual(frappe.db.add_index.call_count, 3)
        self.assertEqual(frappe.reload_doc.call_count, 12 if fresh else 0)

    def test_fresh_install_has_no_bundled_formats(self):
        self.run_setup({}, fresh=True)

    def test_upgrade_preserves_edited_and_disabled_company_formats(self):
        self.run_setup({
            "SI JSI": {"module": "Project Billing", "format_data": "edited Jinja blocks",
                       "css": ".company { color: red; }", "disabled": 1},
            "Project Installment Invoice": {"module": "Project Billing", "html": "edited invoice"},
            "Invoice Gardha": {"module": "Selling", "html": "company-owned invoice"},
        })

    def test_existing_name_from_another_module_does_not_block_install(self):
        self.run_setup({"SI JSI": {"module": "Selling", "html": "existing company format"}})

    def test_migration_does_not_recreate_manually_deleted_formats(self):
        self.run_setup({"Invoice Gardha": {"module": "Selling", "html": "retained format"}})


if __name__ == "__main__":
    unittest.main()
