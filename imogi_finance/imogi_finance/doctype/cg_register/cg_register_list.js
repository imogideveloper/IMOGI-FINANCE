// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

// CG Register list: the money whose owner is not found yet, by its sender, bank and day
frappe.listview_settings["CG Register"] = {
	add_fields: ["status", "docstatus"],
	// (its look as the figures' lists; the branch is one of its Columns, not shown at first)
	master_figures: true,
	oto_hidden_columns: ["_branch"],
	oto_reference: true,
	has_indicator_for_draft: true,
	has_indicator_for_cancelled: true,
	formatters: {
		sender_name: (value) => `<span>${frappe.utils.escape_html(value || "") || "—"}</span>`,
		original_amount: (value) => `<span>${format_currency(value, null, 0)}</span>`,
		// (nothing left: a dash, so what is still open stands out)
		outstanding_amount: (value) => (flt(value) ? `<span>${format_currency(value, null, 0)}</span>` : '<span class="text-muted">—</span>'),
	},
	get_indicator(doc) {
		const colour = { Draft: "red", Open: "orange", "Partially Cleared": "yellow", Cleared: "green", Reversed: "gray", Cancelled: "red" };
		return [__(doc.status), colour[doc.status] || "gray", `status,=,${doc.status}`];
	},
};
