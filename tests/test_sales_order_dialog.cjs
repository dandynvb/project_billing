// Run with node tests/test_sales_order_dialog.cjs (no browser dependencies).
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
(async () => {
  let handlers, dialog, routed, emptyMessage;
  const buttons = {}, calls = [];
  let response = {options: ['JSI-INV-.YYYY.-', 'GGT-INV-.YYYY.-'], default: 'JSI-INV-.YYYY.-', company: 'JSI Company'};
  let failCreate = false;
  const frappe = {
    ui: {form: {on: (_name, value) => { handlers = value; }}, Dialog: class {
      constructor(config) { Object.assign(this, config); dialog = this; }
      show() { this.shown = true; }
      hide() { this.hidden = true; }
      disable_primary_action() { this.disabled = true; }
      enable_primary_action() { this.disabled = false; }
    }},
    model: {can_create: () => true}, datetime: {get_today: () => '2026-12-02'},
    call: async request => {
      calls.push(request);
      if (request.method.endsWith('get_invoice_series')) return {message: response};
      if (failCreate) throw new Error('Server rejected stale series');
      return {message: 'GGT-INV-2026-00001'};
    },
    set_route: (...args) => { routed = args; }, msgprint: message => { emptyMessage = message; }
  };
  vm.runInNewContext(fs.readFileSync('project_billing/public/js/sales_order.js', 'utf8'), {frappe, __: s => s});
  const frm = {doc: {name: 'SO-TEST', company: 'JSI Company', docstatus: 1, custom_pb_enabled: 1,
    custom_pb_terms: [{term_code: 'DP', label: 'DP', invoice_portion: 50}]},
    is_new: () => false, toggle_display: () => {}, add_custom_button: (name, callback) => {buttons[name] = callback;}};
  handlers.refresh(frm);
  await buttons['Create Installment Invoice']();
  assert(dialog.shown);
  const field = dialog.fields.find(f => f.fieldname === 'naming_series');
  assert.equal(field.reqd, 1); assert.equal(field.default, response.default);
  assert.equal(dialog.fields.find(f => f.fieldname === 'company').read_only, 1);
  await dialog.primary_action({term_code: 'DP', posting_date: '2026-12-02', naming_series: response.options[1], company: 'IGNORED'});
  assert.equal(calls.at(-1).args.naming_series, 'GGT-INV-.YYYY.-');
  assert(!('company' in calls.at(-1).args));
  assert(dialog.hidden); assert.equal(dialog.disabled, false);
  assert.equal(routed[2], 'GGT-INV-2026-00001');
  failCreate = true;
  await assert.rejects(dialog.primary_action({term_code: 'DP', naming_series: 'STALE'}));
  assert.equal(dialog.disabled, false);
  response.default = '';
  await buttons['Create Installment Invoice']();
  const blankField = dialog.fields.find(f => f.fieldname === 'naming_series');
  assert.equal(blankField.default, '');
  assert.equal(blankField.options[0], '');
  assert(!blankField.read_only);
  assert.equal(blankField.options.length, response.options.length + 1);
  response = {options: []};
  await buttons['Create Installment Invoice']();
  assert(emptyMessage.includes('Configure Sales Invoice'));
  console.log('PASS: dialog loading/default, required series, selected-series submission, route, server-error retry, empty configuration.');
})();
