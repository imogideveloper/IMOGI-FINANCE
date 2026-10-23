// ERPNext's Tax Withholding Details (the sidebar's Withholding Register) as Tax & Compliance shows it, without
// changing ERPNext's file: its settings (frappe.query_reports[...], set when its script loads) taken as they are set
// and extended:
// - only what a withholding is read by: its category, the supplier, their invoice and its date, the rate, the
//   taxable amount, the tax and the voucher (the party's ID, entity type, NPWP, the grand totals, the other dates
//   and the transaction type out of the table: the name and NPWP on hover);
// - the category by its tax ("PPh 23", the full category on hover), the voucher without its "ACC-", amounts whole,
//   the total row without an average rate;
// - the table one screen wide, never scrolled sideways: each column as wide as its content, the room left shared out;
//   no row numbers and no filter row.
(() => {
	const NAME = "Tax Withholding Details";
	const SHOWN = ["tax_withholding_category", "party_name", "supplier_invoice_no", "supplier_invoice_date", "rate", "total_amount", "tax_amount", "ref_no"];
	const LABELS = {
		tax_withholding_category: __("Category"),
		supplier_invoice_no: __("Invoice No."),
		supplier_invoice_date: __("Invoice Date"),
		party_name: __("Supplier"),
		rate: __("Rate"),
		total_amount: __("DPP"),
		ref_no: __("Voucher"),
	};
	frappe.provide("frappe.query_reports");

	let settings;
	Object.defineProperty(frappe.query_reports, NAME, {
		configurable: true,
		enumerable: true,
		get: () => settings,
		set: (value) => (settings = value && !value._imf ? extend(value) : value),
	});

	function extend(base) {
		return Object.assign(base, {
			_imf: true,
			onload(report) {
				// the other columns hidden from the table before it is drawn (Frappe leaves out hidden ones)
				const render_datatable = report.render_datatable.bind(report);
				report.render_datatable = (...args) => {
					(report.columns || []).forEach((column) => {
						column.hidden = SHOWN.includes(column.fieldname) ? 0 : 1;
						// (the header is its name, set from its label already)
						if (LABELS[column.fieldname]) column.label = column.name = LABELS[column.fieldname];
						// (the amounts' headers over their figures, on the right)
						if (["total_amount", "tax_amount"].includes(column.fieldname)) column.align = "right";
					});
					return render_datatable(...args);
				};
			},
			formatter(value, row, column, data, default_formatter) {
				const field = column.fieldname;
				if (["total_amount", "tax_amount"].includes(field)) {
					const amount = format_number(flt(value), null, 0);
					return `<div style="text-align: right">${data ? amount : `<b>${amount}</b>`}</div>`;
				}
				if (!data) return field === "rate" ? "" : default_formatter(value, row, column, data);
				if (field === "tax_withholding_category" && value) {
					return `<span title="${frappe.utils.escape_html(value)}">${frappe.utils.escape_html(value.split(" - ")[0])}</span>`;
				}
				if (field === "party_name") {
					const title = [data.party, data.tax_id && `NPWP ${data.tax_id}`].filter(Boolean).join(" · ");
					return `<span title="${frappe.utils.escape_html(title)}">${frappe.utils.escape_html(value || data.party || "")}</span>`;
				}
				if (field === "ref_no" && value) {
					const route = `/desk/${frappe.router.slug(data.transaction_type || "Purchase Invoice")}/${encodeURIComponent(value)}`;
					return `<a href="${route}" title="${frappe.utils.escape_html(value)}">${frappe.utils.escape_html(value.replace(/^ACC-/, ""))}</a>`;
				}
				return default_formatter(value, row, column, data);
			},
			get_datatable_options(options) {
				return Object.assign(options, { serialNoColumn: false, inlineFilters: false, layout: "fixed" });
			},
			after_datatable_render(datatable) {
				fit(datatable);
				// again once its rows are drawn and the web font is in (measured in the fallback one, a text is cut)
				setTimeout(() => fit(datatable), 120);
				document.fonts?.ready.then(() => fit(datatable));
				const area = datatable.wrapper;
				if (!area || area._imf_fit_observer) return;
				let timer;
				area._imf_fit_observer = new ResizeObserver(() => {
					clearTimeout(timer);
					timer = setTimeout(() => fit(frappe.query_report.datatable, false), 80);
				});
				area._imf_fit_observer.observe(area);
			},
		});
	}

	// each column as wide as its widest content (rows, total row, header), the room left shared out in proportion;
	// too little: the supplier narrower (whole on hover)
	function fit(datatable, measure = true) {
		if (!datatable?.wrapper) return;
		const columns = datatable.getColumns().filter((column) => !["_rowIndex", "_checkbox"].includes(column.id) && !column.hidden);
		if (measure || columns.some((column) => !column._imf_natural)) {
			columns.forEach((column) => {
				const contents = datatable.wrapper.querySelectorAll(`:is(.dt-scrollable, .dt-footer) .dt-cell--col-${column.colIndex} .dt-cell__content`);
				const header = datatable.wrapper.querySelector(`.dt-header .dt-cell--col-${column.colIndex} .dt-cell__content`);
				const label = header ? text_width(header.textContent.trim(), header) + 30 : 0;
				const width = (content) => {
					const style = getComputedStyle(content);
					return text_width(content.textContent.trim(), content) + parseFloat(style.paddingLeft) + parseFloat(style.paddingRight) + 6;
				};
				column._imf_natural = Math.max(48, label, ...[...contents].map(width));
			});
		}
		const room = datatable.wrapper.clientWidth - columns.length - 32;
		const total = columns.reduce((sum, column) => sum + column._imf_natural, 0);
		const widths = new Map(columns.map((column) => [column, column._imf_natural]));
		if (total <= room) {
			columns.forEach((column) => widths.set(column, Math.floor(column._imf_natural * (room / total))));
		} else {
			const flex = columns.find((column) => column.id === "party_name");
			if (flex) widths.set(flex, Math.max(120, flex._imf_natural - (total - room)));
		}
		let changed = false;
		columns.forEach((column) => {
			const width = widths.get(column);
			if (width === column.width) return;
			datatable.datamanager.updateColumn(column.colIndex, { width });
			changed = true;
		});
		if (changed) datatable.style.refreshColumnWidth();
		datatable.style.setBodyStyle();
	}

	function text_width(text, element) {
		const probe = document.createElement("span");
		probe.style.cssText = "position:absolute;visibility:hidden;white-space:nowrap;left:-9999px;top:0;";
		probe.textContent = text;
		(element.querySelector("b, a, span") || element).appendChild(probe);
		const width = Math.ceil(probe.getBoundingClientRect().width);
		probe.remove();
		return width;
	}
})();
