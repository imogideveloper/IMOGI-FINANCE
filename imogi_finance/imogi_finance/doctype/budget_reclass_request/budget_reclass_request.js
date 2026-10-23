// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

// Budget Reclass Request: budget moved from one cost center / expense account to another. Each side's budget
// shown as it is chosen (what From has left caps the amount); approved by the Approval Setting's Budget line.
frappe.ui.form.on("Budget Reclass Request", {
	setup(frm) {
		imf_budget_queries(frm, [
			["from_cost_center", "from_account"],
			["to_cost_center", "to_account"],
		]);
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
	from_cost_center: (frm) => imf_reclass_position(frm, "from"),
	from_account: (frm) => imf_reclass_position(frm, "from"),
	to_cost_center: (frm) => imf_reclass_position(frm, "to"),
	to_account: (frm) => imf_reclass_position(frm, "to"),
	posting_date(frm) {
		imf_reclass_position(frm, "from");
		imf_reclass_position(frm, "to");
	},
});

async function imf_reclass_position(frm, side) {
	if (frm.doc.docstatus !== 0) return;
	const position = await imf_budget_position(frm, frm.doc[`${side}_cost_center`], frm.doc[`${side}_account`]);
	await frm.set_value({
		[`${side}_budget`]: position.budget || null,
		[`${side}_budget_amount`]: position.budget_amount || 0,
		[`${side}_remaining`]: position.remaining || 0,
	});
}
