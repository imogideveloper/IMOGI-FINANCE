// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

{% include "imogi_finance/public/js/cg_report.js" %}

// CG Reconciliation: as of today by default; the CG account in bold with its bank accounts under it; amounts whole; a difference in
// red. Unregistered: the vouchers that explain it.
imf_minimal_report("CG Reconciliation", {
	filters: [
		{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company", default: frappe.defaults.get_user_default("Company"), reqd: 1 },
		{ fieldname: "as_of_date", label: __("As Of"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1 },
		{ fieldname: "outside_register", label: __("Unregistered"), fieldtype: "Check" },
	],
	formatter(value, row, column, data, default_formatter) {
		const field = column.fieldname;
		const esc = frappe.utils.escape_html;
		if (["register", "ledger", "difference", "amount"].includes(field)) {
			if (value == null || value === "") return "";
			const text = format_number(value, null, 0);
			const red = field === "difference" && flt(value) ? "color: var(--red-600);" : "";
			return `<div style="text-align: right; ${red}">${data?.is_account ? `<b>${text}</b>` : text}</div>`;
		}
		if (field === "label" && value) {
			const name = esc(value.replace(/ - [^-]+$/, ""));
			return `<span title="${esc(value)}">${data?.is_account ? `<b>${name}</b>` : `<span style="padding-left: 16px">${name}</span>`}</span>`;
		}
		if (field === "account" && value) return `<span title="${esc(value)}">${esc(value.replace(/ - [^-]+$/, ""))}</span>`;
		if (field === "remarks") return `<span title="${esc(value || "")}">${esc(value || "")}</span>`;
		return default_formatter(value, row, column, data);
	},
});
