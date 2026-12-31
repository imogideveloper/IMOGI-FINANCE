// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

frappe.listview_settings["CG Clearing"] = {
	add_fields: ["status", "docstatus"],
	has_indicator_for_draft: true,
	has_indicator_for_cancelled: true,
	master_figures: true,
	oto_hidden_columns: ["_branch"],
	oto_reference: true,
	formatters: {
		clearing_type: (value) => `<span>${__(value || "")}</span>`,
		customer: (value) => `<span>${frappe.utils.escape_html(value || "") || "—"}</span>`,
		clearing_amount: (value) => `<span>${format_currency(value, null, 0)}</span>`,
	},
	get_indicator(doc) {
		const colour = { Draft: "red", "Pending Approval": "orange", Approved: "blue", "Waiting for Payment": "orange", Posted: "green", Rejected: "red", Reversed: "gray", Cancelled: "red" };
		return [__(doc.status), colour[doc.status] || "gray", `status,=,${doc.status}`];
	},
};
