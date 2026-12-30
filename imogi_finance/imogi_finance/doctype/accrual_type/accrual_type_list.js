// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

// Accrual Type list (design of the user, 2026-12-30): how many there are, in use, not in use and new this month on top
// (master_figures: otobitz_list_layout.js); the ID, its name, company and accounts, and whether it is in use
frappe.listview_settings["Accrual Type"] = {
	master_figures: true,
	add_fields: ["enabled"],
	after_subject: ["type_name", "company"],
	formatters: {
		type_name: (value) => `<b>${frappe.utils.escape_html(value || "")}</b>`,
		// (by its name, whole on hover: as the grids')
		expense_account: imf_accrual_account,
		accrued_account: imf_accrual_account,
	},
	get_indicator: (doc) => (cint(doc.enabled) ? [__("Aktif"), "green", "enabled,=,1"] : [__("Nonaktif"), "gray", "enabled,<,1"]),
};

function imf_accrual_account(value) {
	const name = String(value || "").replace(/^[\d.]+ - /, "").replace(/ - [^-]+$/, "");
	return `<span title="${frappe.utils.escape_html(value || "")}">${frappe.utils.escape_html(name)}</span>`;
}
