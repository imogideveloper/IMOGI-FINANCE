// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

{% include "imogi_finance/public/js/cg_report.js" %}

// CG Aging: the receipts whose owner is still not found, the oldest first; the age as a pill (red past the limit of CG Settings);
// the bank's text on hover; the table as wide as its area
imf_minimal_report("CG Aging", {
	filters: [
		{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company", default: frappe.defaults.get_user_default("Company"), reqd: 1 },
		{ fieldname: "as_of_date", label: __("As Of"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1 },
		{
			fieldname: "received_in",
			label: __("Received In"),
			fieldtype: "Link",
			options: "Account",
			get_query: () => ({ filters: { company: frappe.query_report.get_filter_value("company"), account_type: ["in", ["Bank", "Cash"]], is_group: 0 } }),
		},
		{
			fieldname: "older_than",
			label: __("Age"),
			fieldtype: "Select",
			options: [
				{ value: "", label: __("Any Age") },
				{ value: "limit", label: __("Over the Limit") },
				{ value: "30", label: __("Over 30 Days") },
				{ value: "90", label: __("Over 90 Days") },
			],
		},
	],
	formatter(value, row, column, data, default_formatter) {
		const field = column.fieldname;
		const esc = frappe.utils.escape_html;
		if (!data) return default_formatter(value, row, column, data);
		if (["original_amount", "cleared", "outstanding"].includes(field)) return `<div style="text-align: right">${format_number(value || 0, null, 0)}</div>`;
		if (field === "days") return `<span class="indicator-pill ${data.late ? "red" : "green"}" title="${__("{0} days", [value])}">${__("{0}d", [value])}</span>`;
		if (field === "sender_name") return `<span title="${esc([value, data.bank_description].filter(Boolean).join(" · "))}">${esc(value || data.bank_description || "")}</span>`;
		if (field === "bank_ledger" && value) return `<span title="${esc(value)}">${esc(value.replace(/ - [^-]+$/, ""))}</span>`;
		return default_formatter(value, row, column, data);
	},
});
