// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

// Additional Budget Request: more budget for a cost center's expense account. Its budget now (current, used,
// remaining, after approval) shown as it is chosen; approved by the Approval Setting's Budget line.
frappe.ui.form.on("Additional Budget Request", {
	setup(frm) {
		imf_budget_queries(frm, [["cost_center", "account"]]);
	},
	onload(frm) {
		imf_budget_request_times(frm);
		if (frm.is_new() && !frm.doc.company) frm.set_value("company", frappe.defaults.get_user_default("Company"));
	},
	refresh(frm) {
		imf_approval_steps(frm);
		imf_budget_request_styles();
		// one label column for every section (the site's forms, auto_trust)
		window.auto_trust?.align_label_column?.(frm);
		imf_budget_approval_buttons(frm);
	},
	cost_center: imf_additional_position,
	account: imf_additional_position,
	posting_date: imf_additional_position,
	amount(frm) {
		frm.set_value("new_budget_amount", flt(frm.doc.budget_amount) + flt(frm.doc.amount));
	},
});

async function imf_additional_position(frm) {
	if (frm.doc.docstatus !== 0) return;
	const position = await imf_budget_position(frm, frm.doc.cost_center, frm.doc.account);
	await frm.set_value({
		budget: position.budget || null,
		budget_amount: position.budget_amount || 0,
		used_amount: position.used || 0,
		remaining_amount: position.remaining || 0,
		new_budget_amount: flt(position.budget_amount) + flt(frm.doc.amount),
	});
}
