// Budget Reclass Request list: its status (approval); From / To by their cost center (the account and full
// names on hover), the amount in whole rupiah: one line each
const imf_brr_short = (value) => frappe.utils.escape_html((value || "").replace(/ - [^-]+$/, ""));
const imf_brr_side = (cost_center, account) =>
	`<span title="${frappe.utils.escape_html(`${cost_center || ""} · ${account || ""}`)}">${imf_brr_short(cost_center)}</span>`;

frappe.listview_settings["Budget Reclass Request"] = {
	add_fields: ["status", "from_account", "to_account"],
	column_order: ["from_cost_center", "to_cost_center", "amount", "posting_date"],
	has_indicator_for_draft: 1,
	get_indicator(doc) {
		const colors = { Draft: "gray", "Pending Approval": "orange", Approved: "green", Rejected: "red", Cancelled: "red" };
		return [__(doc.status), colors[doc.status] || "gray", `status,=,${doc.status}`];
	},
	formatters: {
		from_cost_center: (value, df, doc) => imf_brr_side(value, doc?.from_account),
		to_cost_center: (value, df, doc) => imf_brr_side(value, doc?.to_account),
		amount: (value) => format_currency(value, frappe.boot.sysdefaults.currency, 0),
	},
};
