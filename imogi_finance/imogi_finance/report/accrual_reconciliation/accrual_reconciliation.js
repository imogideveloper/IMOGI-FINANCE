// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

{% include "imogi_finance/public/js/cg_report.js" %}

// Accrual Reconciliation: one row per accrued account, under it its accruals by type and the vouchers not agreeing with the
// register; those outside it when Unregistered is on
imf_minimal_report("Accrual Reconciliation", {
	filters: [
		{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company", default: frappe.defaults.get_user_default("Company"), reqd: 1 },
		{ fieldname: "as_of_date", label: __("As Of"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1 },
		{
			fieldname: "accrued_account",
			label: __("Accrued Account"),
			fieldtype: "Link",
			options: "Account",
			get_query: () => ({ filters: { company: frappe.query_report.get_filter_value("company"), root_type: "Liability", is_group: 0 } }),
		},
		{ fieldname: "outside_register", label: __("Unregistered"), fieldtype: "Check" },
	],
	tree: true,
	name_field: "label",
	initial_depth: 1,
	formatter(value, row, column, data, default_formatter) {
		if (!data) return default_formatter(value, row, column, data);
		const esc = frappe.utils.escape_html;
		if (column.fieldname === "label") {
			// (the account without its company; what is under it a step in)
			if (data.accrual_type) return `<span style="padding-left: 16px">${esc(value)}</span>`;
			if (!data.voucher_no) return `<b title="${esc(value)}">${esc(value.replace(/ - [^-]+$/, ""))}</b>`;
			return `<a style="padding-left: 16px" href="/desk/${frappe.router.slug(data.voucher_type)}/${encodeURIComponent(value)}">${esc(value)}</a>`;
		}
		if (column.fieldname === "status") {
			return value ? `<span class="indicator-pill ${value === "Matched" ? "green" : "red"}">${__(value)}</span>` : "";
		}
		if (column.fieldtype === "Currency") {
			if (value == null) return "";
			const text = format_number(value, null, 0);
			const wrong = column.fieldname === "difference" && value;
			return `<div style="text-align: right${wrong ? "; color: var(--red-600)" : ""}">${data.indent ? text : `<b>${text}</b>`}</div>`;
		}
		return default_formatter(value, row, column, data);
	},
});
