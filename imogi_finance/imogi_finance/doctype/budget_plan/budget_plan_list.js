// Budget Plan list: the cost center by its name (the full one on hover), the total in whole rupiah
frappe.listview_settings["Budget Plan"] = {
	formatters: {
		cost_center: (value) =>
			`<span title="${frappe.utils.escape_html(value || "")}">${frappe.utils.escape_html((value || "").replace(/ - [^-]+$/, ""))}</span>`,
		total_amount: (value) => format_currency(value, frappe.boot.sysdefaults.currency, 0),
	},
};
