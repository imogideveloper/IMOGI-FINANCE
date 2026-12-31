// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

frappe.ui.form.on("CG Settings", {
	setup(frm) {
		frm.set_query("cg_account", () => ({
			filters: { company: frm.doc.company, root_type: "Liability", is_group: 0, disabled: 0, account_type: ["not in", ["Receivable", "Payable"]] },
		}));
		frm.set_query("account", "allowed_accounts", () => ({
			filters: { company: frm.doc.company, is_group: 0, disabled: 0, account_type: ["not in", ["Receivable", "Payable", "Bank", "Cash"]] },
		}));
		frm.set_query("refund_reason", () => ({ filters: { disabled: 0, direction: ["!=", "Receive"] } }));
	},
	async onload(frm) {
		if (!frm.is_new()) return;
		if (!frm.doc.company) frm.set_value("company", frappe.defaults.get_user_default("Company"));
		// (the reason this app ships for it, where the site still has it)
		const { message } = await frappe.db.get_value("Payment Voucher Reason", { name: "Refund ke Customer", disabled: 0 }, "name");
		if (message?.name && !frm.doc.refund_reason) frm.set_value("refund_reason", message.name);
	},
	company(frm) {
		frm.set_value("cg_account", "");
	},
});
