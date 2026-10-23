// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

{% include "imogi_finance/public/js/vat_register.js" %}

// Customer Receipt Control: open receipts by default, how long each is overdue as a pill (green, orange past a week, red
// past a month), amounts whole; each column as wide as what it holds (the customer taking the rest), no row numbers, no filter
// row.
frappe.query_reports["Customer Receipt Control"] = {
	filters: [
		{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company", default: frappe.defaults.get_user_default("Company"), reqd: 1 },
		{ fieldname: "status", label: __("Status"), fieldtype: "Select", default: "Open",
			options: [{ value: "", label: __("All") }, { value: "Open", label: __("Open") }, "Issued", "Partially Paid", "Paid", "Cancelled"] },
		{ fieldname: "branch", label: __("Branch"), fieldtype: "Link", options: "Branch" },
		{ fieldname: "customer", label: __("Customer"), fieldtype: "Link", options: "Customer" },
		{ fieldname: "receipt", label: __("Receipt"), fieldtype: "Link", options: "Customer Receipt" },
		{ fieldname: "sales_invoice", label: __("Sales Invoice"), fieldtype: "Link", options: "Sales Invoice" },
		{ fieldname: "sales_order", label: __("Sales Order"), fieldtype: "Link", options: "Sales Order" },
		{ fieldname: "customer_ref", label: __("Customer Ref No"), fieldtype: "Data" },
		{ fieldname: "from_date", label: __("From"), fieldtype: "Date" },
		{ fieldname: "to_date", label: __("To"), fieldtype: "Date" },
	],
	formatter(value, row, column, data, default_formatter) {
		const field = column.fieldname;
		if (["total_amount", "outstanding_amount"].includes(field)) {
			const text = format_number(value || 0, null, 0);
			return `<div style="text-align: right">${data ? text : `<b>${text}</b>`}</div>`;
		}
		if (!data) return field === "name" ? `<b>${__("Total")}</b>` : "";
		// (a branch by its place, "Bintaro" for "Toyota Trust Bintaro": its whole name on hover)
		if (field === "branch" && value) {
			const esc = frappe.utils.escape_html;
			return `<span title="${esc(value)}">${esc(value.replace(/^Toyota Trust\s+/, ""))}</span>`;
		}
		// (the receipt: what it bills and what has been paid on it, on hover)
		if (field === "name" && value) {
			const lines = [
				data.customer_ref && `${__("Customer Ref No")}: ${data.customer_ref}`,
				...(data.billed || []).map((line) => `${__("Billed")}: ${line}`),
				...(data.payments || []).map((line) => `${__("Paid")}: ${line}`),
			].filter(Boolean);
			// (its own link: Frappe's carries its own title, which would cover this one)
			const esc = frappe.utils.escape_html;
			return `<a href="/desk/customer-receipt/${encodeURIComponent(value)}" title="${esc(lines.join("\n") || value)}">${esc(value)}</a>`;
		}
		if (field === "overdue") {
			if (!value) return "";
			const color = value > 30 ? "red" : value > 7 ? "orange" : "green";
			return `<span class="indicator-pill ${color}">${__("{0}d", [value])}</span>`;
		}
		if (field === "status") {
			const color = { Issued: "blue", "Partially Paid": "orange", Paid: "green", Cancelled: "red" }[value] || "gray";
			return `<span class="indicator-pill ${color}">${__(value)}</span>`;
		}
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
