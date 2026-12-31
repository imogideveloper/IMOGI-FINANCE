// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

frappe.listview_settings["CG Activity"] = {
	add_fields: ["activity"],
	master_figures: true,
	oto_reference: true,
	formatters: {
		// (to the minute)
		activity_date: (value) => `<span>${value ? moment(value).format(`${frappe.datetime.get_user_date_fmt().toUpperCase()} HH:mm`) : ""}</span>`,
		amount: (value) => `<span>${format_currency(value, null, 0)}</span>`,
		// (nothing left, nothing to say: a dash)
		outstanding_amount: (value) => (flt(value) ? `<span>${format_currency(value, null, 0)}</span>` : "<span>—</span>"),
		note: (value) => `<span title="${frappe.utils.escape_html(value || "")}">${frappe.utils.escape_html(value || "") || "—"}</span>`,
	},
	get_indicator(doc) {
		const colour = { Received: "blue", Requested: "orange", Cleared: "green", Rejected: "red", "Clearing Cancelled": "red", "Clearing Reversed": "red", "CG Cancelled": "red", "CG Reversed": "red", Reminder: "orange" };
		return [__(doc.activity), colour[doc.activity] || "gray", `activity,=,${doc.activity}`];
	},
};
