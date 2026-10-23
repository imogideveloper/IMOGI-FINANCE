// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

{% include "imogi_finance/public/js/vat_register.js" %}

// E-materai Register: the receipts with an e-materai, recorded or still to record; amounts whole; each column as wide as what it holds (the customer taking the rest), no row numbers, no filter
// row.
frappe.query_reports["E-materai Register"] = {
	filters: [
		{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company", default: frappe.defaults.get_user_default("Company"), reqd: 1 },
		{ fieldname: "status", label: __("E-materai"), fieldtype: "Select", options: [{ value: "", label: __("All") }, "Recorded", "To Record"] },
		{ fieldname: "branch", label: __("Branch"), fieldtype: "Link", options: "Branch" },
		{ fieldname: "from_date", label: __("From"), fieldtype: "Date", default: frappe.datetime.month_start() },
		{ fieldname: "to_date", label: __("To"), fieldtype: "Date", default: frappe.datetime.month_end() },
	],
	formatter(value, row, column, data, default_formatter) {
		const field = column.fieldname;
		if (["total_amount", "cost"].includes(field)) {
			const text = format_number(value || 0, null, 0);
			return `<div style="text-align: right">${data ? text : `<b>${text}</b>`}</div>`;
		}
		if (!data) return field === "name" ? `<b>${__("Total")}</b>` : "";
		// (a branch by its place, "Bintaro" for "Toyota Trust Bintaro": its whole name on hover)
		if (field === "branch" && value) {
			const esc = frappe.utils.escape_html;
			return `<span title="${esc(value)}">${esc(value.replace(/^Toyota Trust\s+/, ""))}</span>`;
		}
		if (field === "state") return `<span class="indicator-pill ${value === "Recorded" ? "green" : "orange"}">${__(value)}</span>`;
		return default_formatter(value, row, column, data);
	},
	get_datatable_options(options) {
		return Object.assign(options, { serialNoColumn: false, inlineFilters: false, layout: "fixed" });
	},
	after_datatable_render(datatable) {
		imf_vat_register_fit(datatable, true, "customer_name");
		setTimeout(() => imf_vat_register_fit(datatable, true, "customer_name"), 120);
		document.fonts?.ready.then(() => imf_vat_register_fit(datatable, true, "customer_name"));
		const area = datatable.wrapper;
		if (!area || area._imf_fit_observer) return;
		let timer;
		area._imf_fit_observer = new ResizeObserver(() => {
			clearTimeout(timer);
			timer = setTimeout(() => imf_vat_register_fit(frappe.query_report.datatable, false, "customer_name"), 80);
		});
		area._imf_fit_observer.observe(area);
	},
};
