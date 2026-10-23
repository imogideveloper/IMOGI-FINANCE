frappe.listview_settings["Expense Request"] = {
	add_fields: ["status"],
	// the total in whole rupiah, as the reports
	formatters: {
		grand_total: (value) => format_currency(Math.round(flt(value)), frappe.boot.sysdefaults.currency, 0),
		// the requester by the first two words of their name, by first name and initial where the list is narrow
		// (auto_trust CSS); whole on hover
		requested_by: (value) => {
			if (!value) return "";
			const name = frappe.user_info(value).fullname || value;
			const [first, second] = name.split(/\s+/);
			const short = second ? `${first} ${second[0]}.` : first;
			const esc = frappe.utils.escape_html;
			return `<span title="${esc(name)}"><span class="imf-name-long">${esc(second ? `${first} ${second}` : first)}</span><span class="imf-name-short">${esc(short)}</span></span>`;
		},
		// the cost center by its name (its company's suffix on hover)
		cost_center: (value) =>
			value ? `<span title="${frappe.utils.escape_html(value)}">${frappe.utils.escape_html(String(value).replace(/ - [^-]+$/, ""))}</span>` : "",
	},
	has_indicator_for_draft: 1,
	get_indicator(doc) {
		const colors = {
			Draft: "gray",
			"Pending Approval": "orange",
			Approved: "blue",
			Rejected: "red",
			Invoiced: "purple",
			Paid: "green",
			Cancelled: "red",
		};
		return [__(doc.status), colors[doc.status] || "gray", `status,=,${doc.status}`];
	},
};
