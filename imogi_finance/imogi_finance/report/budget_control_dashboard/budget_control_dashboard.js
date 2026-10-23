// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

frappe.query_reports["Budget Control Dashboard"] = {
	filters: [
		{
			fieldname: "company",
			label: __("Company"),
			fieldtype: "Link",
			options: "Company",
			default: frappe.defaults.get_user_default("Company"),
			reqd: 1,
		},
		{
			fieldname: "fiscal_year",
			label: __("Fiscal Year"),
			fieldtype: "Link",
			options: "Fiscal Year",
			default: erpnext.utils.get_fiscal_year(frappe.datetime.get_today()),
			reqd: 1,
		},
		{
			fieldname: "cost_center",
			label: __("Cost Center"),
			fieldtype: "Link",
			options: "Cost Center",
			get_query: () => ({ filters: { company: frappe.query_report.get_filter_value("company") } }),
		},
		{
			fieldname: "account",
			label: __("Expense Account"),
			fieldtype: "Link",
			options: "Account",
			get_query: () => ({
				filters: { company: frappe.query_report.get_filter_value("company"), root_type: "Expense", is_group: 0 },
			}),
		},
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date" },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", default: frappe.datetime.get_today() },
		// one view at a time: each fits the screen (see columns() in the report's py)
		{ fieldname: "view", label: __("View"), fieldtype: "Select", options: "Position\nMovements\nBudget Changes", default: "Position" },
	],
	// cost centers with their budgets (one per expense account) under them
	tree: true,
	name_field: "row_name",
	parent_field: "parent_row",
	// cost centers only at first (the whole year on one screen); their accounts with a click
	initial_depth: 0,
	// no row numbers (the room for the amounts), no filter row under the header (the report's filters do it):
	// a compact table
	get_datatable_options(options) {
		return Object.assign(options, { serialNoColumn: false, inlineFilters: false, layout: "fixed" });
	},
	// the table as wide as its area: every column grows in proportion to its width (never below it: each is as
	// wide as its content needs), again whenever the area changes (the sidebar shown / hidden, the window resized)
	after_datatable_render(datatable) {
		imf_bcd_fit(datatable);
		// (the footer that holds them is drawn after the table)
		setTimeout(imf_bcd_tree_controls, 0);
		const area = datatable.wrapper;
		if (!area || area._imf_fit_observer) return;
		let timer;
		area._imf_fit_observer = new ResizeObserver(() => {
			clearTimeout(timer);
			timer = setTimeout(() => imf_bcd_fit(frappe.query_report.datatable), 80);
		});
		area._imf_fit_observer.observe(area);
	},
	onload(report) {
		imf_bcd_styles();
		report.page.wrapper.addClass("imf-bcd-page");
		imf_bcd_guide();
	},
	// amounts whole and grouped; Available below zero red; the Status with its Committed % in its color; a
	// budget's row opens its Budget; cost centers and the total in bold
	formatter(value, row, column, data, default_formatter) {
		const amounts = ["allocated", "supplement", "reclass", "budget", "to_date", "reservation", "consumption", "reversal", "release", "actual", "reserved", "available"];
		let html = amounts.includes(column.fieldname)
			? `<div style="text-align: right">${format_number(value || 0, null, 0)}</div>`
			: default_formatter(value, row, column, data);
		if (!data) return html;
		if (column.fieldname === "available" && flt(data.available) < 0) html = `<span class="text-danger">${html}</span>`;
		const color = IMF_BCD_STATUS[data.status] || "gray";
		if (column.fieldname === "status" && value) {
			const percent = format_number(flt(data.committed_percent), null, flt(data.committed_percent) % 1 ? 1 : 0);
			html = `<span class="indicator-pill ${color}">${frappe.utils.escape_html(value)} · ${percent}%</span>`;
		}
		if (column.fieldname === "label") {
			const title = frappe.utils.escape_html(data.title || "");
			if (data.budget_record) html = `<a href="/desk/budget/${encodeURIComponent(data.budget_record)}" title="${title}">${html}</a>`;
			else if (title) html = `<span title="${title}">${html}</span>`;
			if (data.is_group || data.is_total) html = `<b>${html}</b>`;
		}
		return html;
	},
};

const IMF_BCD_STATUS = { Unused: "gray", "In Use": "green", Warning: "orange", Critical: "red", "Over Budget": "red", "No Budget": "gray" };

function imf_bcd_fit(datatable) {
	if (!datatable?.wrapper) return;
	const columns = datatable.getColumns().filter((column) => !["_rowIndex", "_checkbox"].includes(column.id));
	// each column's own width (as the report sets it), kept for the next fit
	columns.forEach((column) => (column._imf_base ||= column.width));
	const base = columns.reduce((sum, column) => sum + column._imf_base, 0);
	const room = datatable.wrapper.clientWidth - columns.length - 32;
	const scale = base ? Math.max(1, room / base) : 1;
	const changed = columns.filter((column) => {
		const width = Math.floor(column._imf_base * scale);
		if (width === column.width) return false;
		datatable.datamanager.updateColumn(column.colIndex, { width });
		return true;
	});
	if (changed.length) datatable.style.refreshColumnWidth();
	// the body's scroll area as wide as the rows now (the datatable sizes it once, on render), and as tall as
	// its rows: no scrolling inside the table (Frappe caps it at the window's height), the page scrolls if needed
	datatable.style.setBodyStyle();
	imf_bcd_fit_height(datatable);
}

// the body as tall as all its rows (the virtual list's total height): Frappe caps it at the window's height and
// scrolls inside; again whenever rows are shown / hidden (a cost center opened or closed)
function imf_bcd_fit_height(datatable) {
	const body = datatable?.bodyScrollable;
	if (!body) return;
	const height = datatable.bodyRenderer?.hyperlist?._scrollHeight;
	if (!height || !isFinite(height)) return;
	body.style.setProperty("height", `${height + 2}px`, "important");
	body.style.setProperty("max-height", "none", "important");
	body.style.setProperty("overflow-y", "hidden", "important");
	if (body._imf_rows_observer) return;
	let timer;
	body._imf_rows_observer = new MutationObserver(() => {
		clearTimeout(timer);
		timer = setTimeout(() => imf_bcd_fit_height(datatable), 30);
	});
	body._imf_rows_observer.observe(body, { childList: true, subtree: true });
}

// Frappe's tree controls (Set Level, Expand All / Collapse All) beside the View filter instead of under the
// table (their clicks are handled by the page, wherever they are); the footer's hint is about the table's
// filter row, which this report has not: hidden with it
function imf_bcd_tree_controls() {
	const report = frappe.query_report;
	const view = report?.get_filter("view")?.$wrapper;
	// the whole footer element: Frappe finds its buttons in it (Expand All <-> Collapse All)
	const controls = report?.$tree_footer;
	if (!view || !controls?.length) return;
	$(".imf-bcd-tree").not(controls.parent()).remove();
	if (!controls.parent().hasClass("imf-bcd-tree")) {
		$(`<div class="imf-bcd-tree"><span class="imf-bcd-tree-label">${__("Level")}</span></div>`).append(controls).insertAfter(view);
	}
	report.$report_footer?.hide();
}

// "Cara membaca": closed by default, opened / closed by its button and remembered in this browser (the state on
// <body>: the bar is drawn again on every refresh)
const IMF_BCD_GUIDE_KEY = "imf-bcd-guide-open";

function imf_bcd_guide() {
	let open = false;
	try {
		open = localStorage.getItem(IMF_BCD_GUIDE_KEY) === "1";
	} catch (e) {
		// no storage: closed
	}
	document.body.toggleAttribute("data-imf-bcd-guide", open);
	$(document)
		.off("click.imf-bcd-guide")
		.on("click.imf-bcd-guide", ".imf-gb-toggle", () => {
			const now = !document.body.hasAttribute("data-imf-bcd-guide");
			document.body.toggleAttribute("data-imf-bcd-guide", now);
			try {
				localStorage.setItem(IMF_BCD_GUIDE_KEY, now ? "1" : "0");
			} catch (e) {
				// no storage: for this page only
			}
		});
}

function imf_bcd_styles() {
	if (document.getElementById("imf-bcd-styles")) return;
	$(`<style id="imf-bcd-styles">
		/* a row under the mouse as a light blue block (as the form tables: --bg-blue, light and dark) */
		.imf-bcd-page .dt-scrollable .dt-row:hover > .dt-cell { background-color: var(--bg-blue); }
		/* its header tinted (as the form tables' header: auto_trust's --at-sidebar-active-bg) */
		/* (its content too: Frappe greys it) */
		.imf-bcd-page .datatable .dt-header :is(.dt-row-header, .dt-cell--header, .dt-cell--header .dt-cell__content) {
			background-color: var(--at-sidebar-active-bg, var(--subtle-fg)); }
		/* the tree controls in the filter row, as tall as its fields */
		.imf-bcd-tree { display: flex; align-items: center; gap: 8px; flex: none; padding: 0 8px; margin-top: 10px; margin-bottom: var(--margin-sm, 8px); }
		.imf-bcd-tree-label { color: var(--text-muted); font-size: var(--text-sm); white-space: nowrap; }
		.imf-bcd-tree .tree-footer { width: auto; max-width: none; flex: none; padding: 0; }
		.imf-bcd-tree .input-group { display: flex; flex-wrap: nowrap; align-items: center; gap: 6px; width: auto; }
		.imf-bcd-tree #tree-level { width: 56px !important; max-width: 56px !important; height: 28px; border-radius: var(--border-radius) !important; }
		.imf-bcd-tree .btn { height: 28px; white-space: nowrap; border-radius: var(--border-radius) !important; }
		.imf-gb { background: var(--alert-bg-info); border: 1px solid var(--border-color); border-radius: var(--border-radius-lg, 12px);
			margin-bottom: 12px; color: var(--text-color); font-size: var(--text-sm); }
		/* dark: a quiet surface (Frappe's dark info blue is loud for a bar this size) */
		[data-theme="dark"] .imf-gb { background: var(--subtle-fg); }
		.imf-gb-head { display: flex; align-items: center; gap: 10px; padding: 10px 12px 10px 14px; }
		.imf-gb-icon { color: var(--blue-500); display: inline-flex; flex: none; }
		.imf-gb-title { white-space: nowrap; color: var(--heading-color); font-size: var(--text-base); }
		.imf-gb-formula { color: var(--text-muted); white-space: nowrap; }
		.imf-gb-toggle { margin-left: auto; flex: none; }
		.imf-gb-hide, .imf-gb-body { display: none; }
		body[data-imf-bcd-guide] .imf-gb-body { display: block; }
		body[data-imf-bcd-guide] .imf-gb-hide { display: inline; }
		body[data-imf-bcd-guide] .imf-gb-show { display: none; }
		.imf-gb-body { padding: 0 14px 14px; }
		.imf-gb-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
		@media (max-width: 1199px) { .imf-gb-grid { grid-template-columns: minmax(0, 1fr); } }
		.imf-gb-card { background: var(--card-bg, var(--fg-color)); border: 1px solid var(--border-color); border-radius: var(--border-radius-md);
			padding: 12px 14px; }
		.imf-gb-card h4 { font-size: var(--text-base); font-weight: 600; color: var(--heading-color); margin: 0 0 8px;
			display: flex; align-items: center; gap: 8px; white-space: nowrap; }
		.imf-gb-tag { font-size: var(--text-xs); font-weight: 500; color: var(--text-muted); background: var(--subtle-fg);
			padding: 1px 8px; border-radius: 999px; }
		.imf-gb-card dl { display: grid; grid-template-columns: max-content minmax(0, 1fr); column-gap: 12px; row-gap: 6px; margin: 0; }
		.imf-gb-card dt { font-weight: 600; white-space: nowrap; color: var(--text-color); }
		.imf-gb-card dd { margin: 0; color: var(--text-muted); line-height: 1.45; }
		.imf-gb-status { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: max-content minmax(0, 1fr);
			column-gap: 12px; row-gap: 8px; align-items: center; }
		.imf-gb-status li { display: contents; }
		.imf-gb-status .indicator-pill { justify-self: start; white-space: nowrap; }
		.imf-gb-status li > span:last-child { color: var(--text-muted); }
		.imf-gb-note { color: var(--text-muted); font-size: var(--text-xs); margin: 10px 0 0; }
		.imf-gb-foot { color: var(--text-muted); margin: 12px 0 0; }
	</style>`).appendTo(document.head);
}
