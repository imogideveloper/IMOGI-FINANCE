// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

// Outstanding Approvals: my queue by default (a manager may pick another approver, or all; with none of their
// own waiting, all); how long each has
// waited as a pill (green to a week, orange to a month, red past it); names short (the full ones on hover); the
// table as wide as its area, no row numbers, no filter row; its columns as the screen has room for them
// (imf_oa_columns).
// each kind's short name in the Type column
const IMF_OA_KINDS = {
	"Expense Request": "Expense",
	"Administrative Payment Voucher": "Voucher",
	"Additional Budget Request": "Add Budget",
	"Budget Reclass Request": "Reclass",
	"Request for Quotation": "RFQ",
	"Purchase Order": "PO",
	"Expense Claim": "Claim",
	"Internal Charge": "Charge",
	"Transfer Application": "Transfer",
	"Accrual Release Request": "Release",
	"CG Clearing": "CG",
};

frappe.query_reports["Outstanding Approvals"] = {
	filters: [
		{ fieldname: "approver", label: __("Approver"), fieldtype: "Select", options: [frappe.session.user], default: frappe.session.user },
		{
			fieldname: "document_type",
			label: __("Document Type"),
			fieldtype: "Select",
			options: [
				{ value: "", label: __("All Documents") },
				...["Expense Request", "Administrative Payment Voucher", "Additional Budget Request", "Budget Reclass Request", "Request for Quotation", "Purchase Order", "Expense Claim", "Internal Charge", "Transfer Application", "Accrual Release Request", "CG Clearing"].map(
					(doctype) => ({ value: doctype, label: __(doctype) })
				),
			],
		},
		{
			fieldname: "older_than",
			label: __("Waiting"),
			fieldtype: "Select",
			options: [
				{ value: "", label: __("Any Time") },
				{ value: "7", label: __("Over 7 Days") },
				{ value: "30", label: __("Over 30 Days") },
			],
		},
	],
	// a manager: the approvers with something waiting, and all of them
	async onload(report) {
		// nothing waiting: said as good news, not as an empty table
		report.get_no_result_message = () => `<div class="msg-box no-border imf-oa-empty">
			${frappe.utils.icon("circle-check", "xl")}
			<p>${__("Nothing is waiting for approval here.")}</p>
		</div>`;
		report.page.wrapper.addClass("imf-oa-page");
		// (its columns chosen on every drawing, the report's columns as they come back: ERPNext redraws a table it
		// has with the columns it is given; again when the screen crosses a width)
		const render = report.render_datatable.bind(report);
		report.render_datatable = function () {
			imf_oa_columns(this);
			return render();
		};
		let shape = imf_oa_shape();
		$(window).on("resize.imf_oa", frappe.utils.debounce(() => {
			if (imf_oa_shape() === shape || !report.columns?.length || frappe.get_route_str() !== "query-report/Outstanding Approvals") return;
			shape = imf_oa_shape();
			report.render_datatable();
		}, 150));
		const users = await frappe.xcall("imogi_finance.imogi_finance.report.outstanding_approvals.outstanding_approvals.get_approvers");
		const filter = report.get_filter("approver");
		const me = frappe.session.user;
		const options = [{ value: me, label: __("Me") }];
		users.filter((user) => user.value !== me).forEach((user) => options.push(user));
		if (users.length && (frappe.user.has_role("Accounts Manager") || frappe.user.has_role("System Manager"))) {
			options.push({ value: "All Approvers", label: __("All Approvers") });
		} else {
			filter.$wrapper.hide();
		}
		filter.df.options = options;
		filter.refresh();
		// a manager with nothing of their own waiting: everyone's queue at once
		const manager = options.some((option) => option.value === "All Approvers");
		const value = manager && !users.some((user) => user.value === me) ? "All Approvers" : me;
		filter.set_input(value);
		if (value !== me) report.refresh();
	},
	formatter(value, row, column, data, default_formatter) {
		if (!data) {
			if (column.fieldname === "amount") return `<div style="text-align: right"><b>${format_number(value || 0, null, 0)}</b></div>`;
			// ("Total" in the first column, the others' totals none: days, levels are not added up)
			if (column.fieldname === "document") return `<b>${__("Total")}</b>`;
			return "";
		}
		const field = column.fieldname;
		if (field === "amount") return `<div style="text-align: right">${format_number(value || 0, null, 0)}</div>`;
		if (field === "days") {
			const color = value > 30 ? "red" : value > 7 ? "orange" : "green";
			const since = data.since ? frappe.datetime.str_to_user(data.since) : "";
			// (short: "45d"; the days and since when on hover)
			return `<span class="indicator-pill ${color}" title="${__("{0} days, since {1}", [value, since])}">${__("{0}d", [value])}</span>`;
		}
		// (the full name, also one's own: Frappe's full_name says "You")
		if (["requested_by", "approver"].includes(field) && value) {
			const name = data[`${field}_name`] || value;
			return `<span title="${frappe.utils.escape_html(value)}">${frappe.utils.escape_html(name)}</span>`;
		}
		// the document without its "PUR-" / "ACC-" (its kind and whole name on hover)
		if (field === "document" && value) {
			const route = `/desk/${frappe.router.slug(data.document_type)}/${encodeURIComponent(value)}`;
			return `<a href="${route}" title="${frappe.utils.escape_html(`${__(data.document_type)} ${value}`)}">${frappe.utils.escape_html(value.replace(/^(PUR|ACC|HR)-/, ""))}</a>`;
		}
		if (field === "cost_center" && value) {
			return `<span title="${frappe.utils.escape_html(value)}">${frappe.utils.escape_html(value.replace(/ - [^-]+$/, ""))}</span>`;
		}
		if (field === "title" && value) {
			const title = [value, data.details && data.details !== value && data.details, data.requested_by_name && __("Requested by {0}", [data.requested_by_name])]
				.filter(Boolean)
				.join(" · ");
			return `<span title="${frappe.utils.escape_html(title)}">${frappe.utils.escape_html(value)}</span>`;
		}
		// its kind, short (the whole name on hover)
		if (field === "document_type" && value) {
			return `<span title="${frappe.utils.escape_html(__(value))}">${frappe.utils.escape_html(__(IMF_OA_KINDS[value] || value))}</span>`;
		}
		return default_formatter(value, row, column, data);
	},
	get_datatable_options(options) {
		return Object.assign(options, { serialNoColumn: false, inlineFilters: false, layout: "fixed" });
	},
	after_datatable_render(datatable) {
		// (measured anew: its rows and columns are another report's now; again once its rows are drawn, which can
		// come a moment after)
		datatable._imf_measured = false;
		imf_oa_fit(datatable);
		setTimeout(() => {
			datatable._imf_measured = false;
			imf_oa_fit(datatable);
		}, 120);
		// (and once the web font is in: measured in the fallback one, "Line 1/3" came out a little short)
		document.fonts?.ready.then(() => {
			datatable._imf_measured = false;
			imf_oa_fit(datatable);
		});
		const area = datatable.wrapper;
		if (!area || area._imf_fit_observer) return;
		let timer;
		area._imf_fit_observer = new ResizeObserver(() => {
			clearTimeout(timer);
			timer = setTimeout(() => imf_oa_fit(frappe.query_report.datatable), 80);
		});
		area._imf_fit_observer.observe(area);
	},
};

// the columns the screen has room for: the Type left out up to 1400px (each document's kind is in its number,
// ER / APV / RFQ ..., and on hover); the approver for everyone's queue, the requester for one's own, both from
// 1600px
const imf_oa_shape = () => `${window.innerWidth > 1400 ? "type" : ""}|${window.innerWidth >= 1600 ? "both" : ""}`;

function imf_oa_columns(report) {
	const every = report.get_filter_value("approver") === "All Approvers";
	const wide = window.innerWidth >= 1600;
	for (const column of report.columns || []) {
		if (column.fieldname === "document_type") column.hidden = window.innerWidth > 1400 ? 0 : 1;
		if (column.fieldname === "approver") column.hidden = every ? 0 : 1;
		if (column.fieldname === "requested_by") column.hidden = every && !wide ? 1 : 0;
	}
}

// each column as wide as its widest content (its header too), measured on every render; the table as wide as its
// area: room left shared out, room short taken from the Subject only (its text whole on hover)
// a text's width as the element shows it (its font, letter spacing, weight): measured in a hidden copy inside it
function imf_oa_text_width(text, element) {
	const probe = document.createElement("span");
	probe.style.cssText = "position:absolute;visibility:hidden;white-space:nowrap;left:-9999px;top:0;";
	probe.textContent = text;
	(element.querySelector("b, a, span") || element).appendChild(probe);
	// (its exact width, rounded up: offsetWidth rounds down, a text 65.4px wide was given 65px and cut)
	const width = Math.ceil(probe.getBoundingClientRect().width);
	probe.remove();
	return width;
}

function imf_oa_fit(datatable) {
	if (!datatable?.wrapper) return;
	const columns = datatable.getColumns().filter((column) => !["_rowIndex", "_checkbox"].includes(column.id) && !column.hidden);
	if (!datatable._imf_measured) {
		columns.forEach((column) => {
			// (its rows and its total row: the total in bold)
			const contents = datatable.wrapper.querySelectorAll(
				`:is(.dt-scrollable, .dt-footer) .dt-cell--col-${column.colIndex} .dt-cell__content`
			);
			// (a header: its label's own width, measured in its font, and room for its padding, sort mark and menu)
			const header = datatable.wrapper.querySelector(`.dt-header .dt-cell--col-${column.colIndex} .dt-cell__content`);
			const label = header ? imf_oa_text_width(header.textContent.trim(), header) + 30 : 0;
			// (a cell: its text's width in its font, plus its padding; a pill: the pill's own width)
			const width = (content) => {
				const pill = content.querySelector(".indicator-pill");
				if (pill) return pill.offsetWidth + 16;
				const style = getComputedStyle(content);
				return imf_oa_text_width(content.textContent.trim(), content) + parseFloat(style.paddingLeft) + parseFloat(style.paddingRight) + 4;
			};
			column._imf_natural = Math.max(48, label, ...[...contents].map(width));
		});
		datatable._imf_measured = true;
	}
	const room = datatable.wrapper.clientWidth - columns.length - 32;
	const total = columns.reduce((sum, column) => sum + column._imf_natural, 0);
	const widths = new Map(columns.map((column) => [column, column._imf_natural]));
	if (total <= room) {
		columns.forEach((column) => widths.set(column, Math.floor(column._imf_natural * (room / total))));
	} else {
		const subject = columns.find((column) => column.id === "title");
		if (subject) widths.set(subject, Math.max(120, subject._imf_natural - (total - room)));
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
