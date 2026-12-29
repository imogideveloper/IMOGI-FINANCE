// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

// Open Advances: this year's open advances by default (oldest first); the party by name (its kind and ID on hover),
// amounts whole, the status and age as pills (open past a month red); the table as wide as its area.
frappe.query_reports["Open Advances"] = {
	filters: [
		{
			fieldname: "company",
			label: __("Company"),
			fieldtype: "Link",
			options: "Company",
			default: frappe.defaults.get_user_default("Company"),
			reqd: 1,
		},
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date", default: frappe.datetime.year_start(), reqd: 1 },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1 },
		{
			fieldname: "party_type",
			label: __("Party Type"),
			fieldtype: "Select",
			options: [
				{ value: "", label: __("All Parties") },
				{ value: "Supplier", label: __("Supplier") },
				{ value: "Customer", label: __("Customer") },
				{ value: "Employee", label: __("Employee") },
			],
			on_change: () => {
				frappe.query_report.set_filter_value("party", "");
				frappe.query_report.refresh();
			},
		},
		{
			fieldname: "party",
			label: __("Party"),
			fieldtype: "Dynamic Link",
			options: "party_type",
			depends_on: "eval:doc.party_type",
		},
		{
			fieldname: "status",
			label: __("Status"),
			fieldtype: "Select",
			options: [
				{ value: "Open", label: __("Not Fully Used") },
				{ value: "", label: __("All") },
				{ value: "Settled", label: __("Settled") },
			],
			default: "Open",
		},
	],
	formatter(value, row, column, data, default_formatter) {
		const field = column.fieldname;
		if (["advance", "used", "outstanding"].includes(field)) {
			const text = format_number(value || 0, null, 0);
			return `<div style="text-align: right">${data ? text : `<b>${text}</b>`}</div>`;
		}
		// (ages are not added up)
		if (!data) return field === "days" ? "" : default_formatter(value, row, column, data);
		if (field === "party" && value) {
			const title = `${__(data.party_type)} · ${value}`;
			return `<a href="/desk/${frappe.router.slug(data.party_type)}/${encodeURIComponent(value)}" title="${frappe.utils.escape_html(title)}">${frappe.utils.escape_html(data.party_name || value)}</a>`;
		}
		// the voucher without its "ACC-" / "HR-" (the whole name on hover)
		if (field === "voucher_no" && value) {
			return `<a href="/desk/${frappe.router.slug(data.voucher_type)}/${encodeURIComponent(value)}" title="${frappe.utils.escape_html(`${__(data.voucher_type)} ${value}`)}">${frappe.utils.escape_html(value.replace(/^(ACC|HR)-/, ""))}</a>`;
		}
		if (field === "status") {
			const color = { Open: "orange", Partly: "blue", Settled: "green", "Refund - Unmatched": "red" }[value] || "gray";
			return `<span class="indicator-pill ${color}">${__(value)}</span>`;
		}
		if (field === "days") {
			const color = data.status === "Settled" ? "gray" : value > 30 ? "red" : value > 7 ? "orange" : "green";
			return `<span class="indicator-pill ${color}" title="${__("{0} days", [value])}">${__("{0}d", [value])}</span>`;
		}
		return default_formatter(value, row, column, data);
	},
	get_datatable_options(options) {
		return Object.assign(options, { serialNoColumn: false, inlineFilters: false, layout: "fixed" });
	},
	after_datatable_render(datatable) {
		imf_ap_fit(datatable);
		const area = datatable.wrapper;
		if (!area || area._imf_fit_observer) return;
		let timer;
		area._imf_fit_observer = new ResizeObserver(() => {
			clearTimeout(timer);
			timer = setTimeout(() => imf_ap_fit(frappe.query_report.datatable), 80);
		});
		area._imf_fit_observer.observe(area);
	},
};

// the table as wide as its area: each column grows in proportion to its own width
function imf_ap_fit(datatable) {
	if (!datatable?.wrapper) return;
	const columns = datatable.getColumns().filter((column) => !["_rowIndex", "_checkbox"].includes(column.id) && !column.hidden);
	columns.forEach((column) => (column._imf_base ||= column.width));
	const base = columns.reduce((sum, column) => sum + column._imf_base, 0);
	const room = datatable.wrapper.clientWidth - columns.length - 32;
	const scale = base ? Math.max(1, room / base) : 1;
	let changed = false;
	columns.forEach((column) => {
		const width = Math.floor(column._imf_base * scale);
		if (width === column.width) return;
		datatable.datamanager.updateColumn(column.colIndex, { width });
		changed = true;
	});
	if (changed) datatable.style.refreshColumnWidth();
	datatable.style.setBodyStyle();
}
