// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

frappe.ui.form.on("Accrual Type", {
	setup(frm) {
		const own = (filters) => () => ({ filters: { company: frm.doc.company, is_group: 0, ...filters } });
		frm.set_query("expense_account", own({ root_type: "Expense" }));
		frm.set_query("accrued_account", own({ root_type: "Liability", account_type: ["!=", "Payable"] }));
	},
	onload(frm) {
		if (frm.is_new() && !frm.doc.company) frm.set_value("company", frappe.defaults.get_user_default("Company"));
	},
});
