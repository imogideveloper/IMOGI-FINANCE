// Additional Budget Request list: its status (approval); the cost center and account by their names (the full
// ones on hover), the amount in whole rupiah: one line each
const imf_abr_short = (value) => frappe.utils.escape_html((value || "").replace(/ - [^-]+$/, ""));
const imf_abr_account = (value) => frappe.utils.escape_html((value || "").replace(/ - [^-]+$/, "").replace(/^[\d.]+ - /, ""));

frappe.listview_settings["Additional Budget Request"] = {
	add_fields: ["status"],
	has_indicator_for_draft: 1,
	get_indicator(doc) {
		const colors = { Draft: "gray", "Pending Approval": "orange", Approved: "green", Rejected: "red", Cancelled: "red" };
		return [__(doc.status), colors[doc.status] || "gray", `status,=,${doc.status}`];
	},
	formatters: {
		cost_center: (value) => `<span title="${frappe.utils.escape_html(value || "")}">${imf_abr_short(value)}</span>`,
		account: (value) => `<span title="${frappe.utils.escape_html(value || "")}">${imf_abr_account(value)}</span>`,
		amount: (value) => format_currency(value, frappe.boot.sysdefaults.currency, 0),
	},
};
