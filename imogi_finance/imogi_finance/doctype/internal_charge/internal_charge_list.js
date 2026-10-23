// Internal Charge list: its status (approval, then posting), the total in whole rupiah, the cost center that paid it
// by its name
frappe.listview_settings["Internal Charge"] = {
	add_fields: ["status"],
	has_indicator_for_draft: 1,
	get_indicator(doc) {
		const colors = { Draft: "gray", "Pending Approval": "orange", Approved: "blue", Posted: "green", Rejected: "red", Cancelled: "red" };
		return [__(doc.status), colors[doc.status] || "gray", `status,=,${doc.status}`];
	},
	formatters: {
		total: (value) => format_currency(Math.round(flt(value)), frappe.boot.sysdefaults.currency, 0),
		source_cost_center: (value) =>
			value ? `<span title="${frappe.utils.escape_html(value)}">${frappe.utils.escape_html(String(value).replace(/ - [^-]+$/, ""))}</span>` : "",
	},
};
