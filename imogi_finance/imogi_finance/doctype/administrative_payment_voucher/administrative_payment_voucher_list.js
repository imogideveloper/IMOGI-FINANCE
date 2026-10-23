// Administrative Payment Voucher list: its status (approval, then posting)
frappe.listview_settings["Administrative Payment Voucher"] = {
	add_fields: ["status", "direction"],
	has_indicator_for_draft: 1,
	get_indicator(doc) {
		const colors = {
			Draft: "gray",
			"Pending Approval": "orange",
			Approved: "blue",
			Rejected: "red",
			Posted: "green",
			Cancelled: "red",
		};
		return [__(doc.status), colors[doc.status] || "gray", `status,=,${doc.status}`];
	},
	formatters: {
		// the total in whole rupiah, as the reports
		total: (value) => format_currency(Math.round(flt(value)), frappe.boot.sysdefaults.currency, 0),
		// the cost center by its name (its company's suffix on hover)
		cost_center: (value) =>
			value ? `<span title="${frappe.utils.escape_html(value)}">${frappe.utils.escape_html(String(value).replace(/ - [^-]+$/, ""))}</span>` : "",
		// money out / in
		direction: (value) =>
			value === "Receive"
				? `<span class="indicator-pill green">${__("Receive")}</span>`
				: `<span class="indicator-pill orange">${__("Pay")}</span>`,
	},
};
