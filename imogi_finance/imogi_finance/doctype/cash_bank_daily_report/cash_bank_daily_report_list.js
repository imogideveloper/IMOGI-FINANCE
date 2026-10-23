// Cash Bank Daily Report list: its status (Closed green, waiting orange), the closing balance in whole rupiah, the
// account by its name
frappe.listview_settings["Cash Bank Daily Report"] = {
	add_fields: ["status"],
	has_indicator_for_draft: 1,
	get_indicator(doc) {
		const colors = { Draft: "gray", "Pending Approval": "orange", Closed: "green", Cancelled: "red" };
		return [__(doc.status), colors[doc.status] || "gray", `status,=,${doc.status}`];
	},
	formatters: {
		closing_balance: (value) => format_currency(Math.round(flt(value)), frappe.boot.sysdefaults.currency, 0),
		account: (value) =>
			value ? `<span title="${frappe.utils.escape_html(value)}">${frappe.utils.escape_html(String(value).replace(/ - [^-]+$/, "").replace(/^[\d.]+ - /, ""))}</span>` : "",
	},
};
