// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

{% include "imogi_finance/public/js/cg_report.js" %}

// Accrual Aging: the accruals outstanding on a date by how long, oldest first
imf_minimal_report("Accrual Aging", {
	filters: [
		{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company", default: frappe.defaults.get_user_default("Company"), reqd: 1 },
		{ fieldname: "as_of_date", label: __("As Of"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1 },
		{ fieldname: "branch", label: __("Branch"), fieldtype: "Link", options: "Branch" },
		{ fieldname: "accrual_type", label: __("Accrual Type"), fieldtype: "Link", options: "Accrual Type" },
		{ fieldname: "cost_center", label: __("Cost Center"), fieldtype: "Link", options: "Cost Center" },
		{
			fieldname: "older_than",
			label: __("Age"),
			fieldtype: "Select",
			options: [
				{ value: "", label: __("Any Age") },
				{ value: "30", label: __("Over 30 Days") },
				{ value: "60", label: __("Over 60 Days") },
				{ value: "90", label: __("Over 90 Days") },
			],
		},
		{
			fieldname: "based_on",
			label: __("Aged From"),
			fieldtype: "Select",
			options: [
				{ value: "Posting Date", label: __("Posting Date") },
				{ value: "Service Month", label: __("End of Service Month") },
			],
			default: "Posting Date",
		},
	],
	formatter(value, row, column, data, default_formatter) {
		if (column.fieldtype === "Currency") {
			if (!value) return "";
			const text = format_number(value, null, 0);
			return `<div style="text-align: right">${data?.accrual_register ? text : `<b>${text}</b>`}</div>`;
		}
		if (column.fieldname === "days") {
			if (!data?.accrual_register) return "";
			const colour = value > 90 ? "red" : value > 30 ? "orange" : "green";
			return `<div style="text-align: right"><span class="indicator-pill ${colour}">${__("{0} hari", [value])}</span></div>`;
		}
		return default_formatter(value, row, column, data);
	},
});
