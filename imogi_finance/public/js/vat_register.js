// The VAT registers' report settings (VAT Input Register, VAT Output Register: included by each), one look:
// the month by default; a status pill per row (its tax invoice verified, to review, or a journal: one to review a
// click away from it), the To Review card a filter; amounts whole,
// a difference red; the party and the tax invoice by name (their full name / NPWP / date on hover); no row numbers
// and no filter row, the table as wide as its area.
function imf_vat_register(side) {
	const month_start = frappe.datetime.month_start();
	const month_end = frappe.datetime.month_end();
	const PILLS = {
		Verified: "green",
		"Needs Review": "orange",
		Mismatch: "red",
		"No Tax Invoice": "red",
		Journal: "gray",
	};
	return {
		filters: [
			{
				fieldname: "company",
				label: __("Company"),
				fieldtype: "Link",
				options: "Company",
				default: frappe.defaults.get_user_default("Company"),
				reqd: 1,
			},
			{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date", default: month_start, reqd: 1 },
			{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", default: month_end, reqd: 1 },
			{
				fieldname: "party",
				label: side === "Input" ? __("Supplier") : __("Customer"),
				fieldtype: "Link",
				options: side === "Input" ? "Supplier" : "Customer",
			},
			{
				fieldname: "status",
				label: __("Status"),
				fieldtype: "Select",
				// (empty: every status, the filter's name shown as its placeholder)
				options: [
					{ value: "", label: __("Status") },
					{ value: "Verified", label: __("Verified") },
					{ value: "To Review", label: __("To Review") },
				],
			},
		],
		formatter(value, row, column, data, default_formatter) {
			// the total row: whole amounts too
			if (!data && ["dpp", "ppn"].includes(column.fieldname)) return `<div style="text-align: right"><b>${format_number(value || 0, null, 0)}</b></div>`;
			if (!data) return default_formatter(value, row, column, data);
			const field = column.fieldname;
			if (["dpp", "ppn"].includes(field)) {
				if (field === "dpp" && data.status === "Journal") return `<div style="text-align: right" class="text-muted">—</div>`;
				// the invoice's DPP / PPN red when the tax invoice's differs (the tax invoice's and the difference on hover)
				const off = flt(field === "ppn" ? data.difference : data.dpp_difference);
				const title = !off
					? ""
					: field === "ppn"
					? __("Tax invoice PPN {0}, difference {1}", [format_number(data.faktur_ppn, null, 0), format_number(data.difference, null, 0)])
					: __("Tax invoice value {0}, difference {1}", [format_number(data.faktur_dpp, null, 0), format_number(data.dpp_difference, null, 0)]);
				return `<div style="text-align: right" class="${off ? "text-danger" : ""}" title="${title}">${format_number(value || 0, null, 0)}</div>`;
			}
			if (field === "status") {
				const color = PILLS[value] || "gray";
				const title = data.status === "Journal" ? frappe.utils.escape_html(data.remark || "") : "";
				const pill = `<span class="indicator-pill ${color} imf-vr-pill" title="${title}">${__(value)}</span>`;
				// one to look at: a click away (its tax invoice, to verify or correct; an invoice without one, to add it)
				const target =
					["Needs Review", "Mismatch"].includes(value) && data.tax_invoice
						? `/desk/tax-invoice-ocr-upload/${encodeURIComponent(data.tax_invoice)}`
						: value === "No Tax Invoice"
						? `/desk/${frappe.router.slug(data.voucher_type)}/${encodeURIComponent(data.voucher_no)}`
						: null;
				return target ? `<a href="${target}" class="imf-vr-pill-link">${pill}</a>` : pill;
			}
			// the voucher without its "ACC-" (the whole name on hover); a journal counted in it as a small mark
			if (field === "voucher_no" && value) {
				const route = `/desk/${frappe.router.slug(data.voucher_type)}/${encodeURIComponent(value)}`;
				const mark = data.journals
					? ` <span class="imf-vr-jv" title="${__("Includes {0}", [frappe.utils.escape_html(data.journals)])}">${frappe.utils.icon("link", "xs")}</span>`
					: "";
				return `<a href="${route}" title="${frappe.utils.escape_html(value)}">${frappe.utils.escape_html(value.replace(/^ACC-/, ""))}</a>${mark}`;
			}
			if (field === "party" && value) {
				const title = [value, data.npwp && `NPWP ${data.npwp}`].filter(Boolean).join(" · ");
				return `<span title="${frappe.utils.escape_html(title)}">${frappe.utils.escape_html(data.party_name || value)}</span>`;
			}
			if (field === "party" && data.status === "Journal") {
				return `<span class="text-muted" title="${frappe.utils.escape_html(data.remark || "")}">${frappe.utils.escape_html(data.remark || "")}</span>`;
			}
			if (field === "tax_invoice_no" && value) {
				const date = data.tax_invoice_date ? frappe.datetime.str_to_user(data.tax_invoice_date) : "";
				return `<a href="/desk/tax-invoice-ocr-upload/${encodeURIComponent(data.tax_invoice)}" title="${frappe.utils.escape_html(date)}">${frappe.utils.escape_html(value)}</a>`;
			}
			return default_formatter(value, row, column, data);
		},
		// the Faktur Pajak Keluaran of the month as CoreTax imports them (coretax.py): the invoices without one yet
		onload(report) {
			if (side !== "Output") return;
			report.page.add_inner_button(__("CoreTax XML"), () => imf_coretax_xml(report));
		},
		get_datatable_options(options) {
			return Object.assign(options, { serialNoColumn: false, inlineFilters: false, layout: "fixed" });
		},
		// the table as wide as its area: each column as wide as its content, the room left shared out
		after_datatable_render(datatable) {
			imf_vat_register_fit(datatable);
			// again once its rows are drawn (the body comes a moment after this), and once the web font is in (measured
			// in the fallback one, a text comes out a little short and is cut)
			setTimeout(() => imf_vat_register_fit(datatable), 120);
			document.fonts?.ready.then(() => imf_vat_register_fit(datatable));
			imf_vat_review_card();
			if (!document.getElementById("imf-vr-styles")) {
				$(`<style id="imf-vr-styles">
					.imf-vr-jv { margin-left: 4px; color: var(--text-muted); }
					.imf-vr-jv .icon { margin: 0; vertical-align: -1px; }
					.imf-vr-pill-link, .imf-vr-pill-link:hover { text-decoration: none; }
					.imf-vr-pill-link .indicator-pill { cursor: pointer; }
					.imf-vr-pill-link:hover .indicator-pill { filter: brightness(0.95); box-shadow: 0 0 0 1px currentColor; }
					.imf-vr-review-card { cursor: pointer; border-radius: var(--border-radius-md, 8px); }
					.imf-vr-review-card:hover { background: var(--bg-blue); }
				</style>`).appendTo(document.head);
			}
			const area = datatable.wrapper;
			if (!area || area._imf_fit_observer) return;
			let timer;
			area._imf_fit_observer = new ResizeObserver(() => {
				clearTimeout(timer);
				timer = setTimeout(() => imf_vat_register_fit(frappe.query_report.datatable, false), 80);
			});
			area._imf_fit_observer.observe(area);
		},
	};
}

function imf_vat_register_fit(datatable, measure = true, flexible = "party") {
	if (!datatable?.wrapper) return;
	const columns = datatable.getColumns().filter((column) => !["_rowIndex", "_checkbox"].includes(column.id) && !column.hidden);
	// each column as wide as its widest content (its rows, its total row in bold, its header), measured again on
	// each render (other filters, other rows); on a resize the same
	if (measure || columns.some((column) => !column._imf_natural)) {
		columns.forEach((column) => {
			const contents = datatable.wrapper.querySelectorAll(
				`:is(.dt-scrollable, .dt-footer) .dt-cell--col-${column.colIndex} .dt-cell__content`
			);
			// (a header: its label's own width, and room for its padding, sort mark and menu)
			const header = datatable.wrapper.querySelector(`.dt-header .dt-cell--col-${column.colIndex} .dt-cell__content`);
			const label = header ? imf_vat_text_width(header.textContent.trim(), header) + 30 : 0;
			// (a cell: its text's width in its font, plus its padding; a pill: the pill's own width)
			const width = (content) => {
				const pill = content.querySelector(".indicator-pill");
				if (pill) return pill.offsetWidth + 16;
				const style = getComputedStyle(content);
				// (+6: the cell's own border and a little to spare; the text's fraction of a pixel is in its width, rounded up)
				return imf_vat_text_width(content.textContent.trim(), content) + parseFloat(style.paddingLeft) + parseFloat(style.paddingRight) + 6;
			};
			column._imf_natural = Math.max(48, label, ...[...contents].map(width));
		});
	}
	// the room left shared out in proportion; too little: the flexible column (the party: a journal's remark there)
	// narrower, whole on hover
	const room = datatable.wrapper.clientWidth - columns.length - 32;
	const total = columns.reduce((sum, column) => sum + column._imf_natural, 0);
	const widths = new Map(columns.map((column) => [column, column._imf_natural]));
	if (total <= room) {
		columns.forEach((column) => widths.set(column, Math.floor(column._imf_natural * (room / total))));
	} else {
		const flex = columns.find((column) => column.id === flexible);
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

// the To Review card a filter: a click shows only those (again: all of them)
function imf_vat_review_card() {
	const report = frappe.query_report;
	const card = [...(report?.page?.wrapper?.[0]?.querySelectorAll(".report-summary .summary-item") || [])].find(
		(item) => item.querySelector(".summary-label")?.textContent.trim() === __("To Review")
	);
	if (!card || card._imf_review) return;
	card._imf_review = true;
	card.classList.add("imf-vr-review-card");
	const showing = report.get_filter_value("status") === "To Review";
	card.title = showing ? __("Show all") : __("Show only these");
	card.addEventListener("click", () => report.set_filter_value("status", showing ? "" : "To Review"));
}

function imf_vat_text_width(text, element) {
	const probe = document.createElement("span");
	probe.style.cssText = "position:absolute;visibility:hidden;white-space:nowrap;left:-9999px;top:0;";
	probe.textContent = text;
	(element.querySelector("b, a, span") || element).appendChild(probe);
	// (its exact width, rounded up: offsetWidth rounds down, a text 65.4px wide was given 65px and cut)
	const width = Math.ceil(probe.getBoundingClientRect().width);
	probe.remove();
	return width;
}

// check first (what keeps the file from CoreTax, each to fix), then the file
async function imf_coretax_xml(report) {
	const filters = report.get_filter_values();
	const args = { company: filters.company, from_date: filters.from_date, to_date: filters.to_date, party: filters.party || "" };
	const { invoices, problems } = await frappe.xcall("imogi_finance.coretax.check_output_xml", args);
	if (problems.length) {
		frappe.msgprint({
			title: __("Not Ready for CoreTax"),
			indicator: "orange",
			message: `<p>${__("Fix these first, then export again:")}</p><ul>${problems.map((p) => `<li>${p}</li>`).join("")}</ul>`,
		});
		return;
	}
	window.open(`/api/method/imogi_finance.coretax.download_output_xml?${new URLSearchParams(args)}`);
	frappe.show_alert({
		message: __("{0} invoice(s) in the file: upload it in CoreTax (e-Faktur > Pajak Keluaran > Impor Data).", [invoices.length]),
		indicator: "green",
	});
}
