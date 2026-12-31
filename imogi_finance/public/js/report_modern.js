// Every query report in one design (report_modern.css): the filters that say what is shown in one row, the rest behind
// "Filter" and the check boxes behind "Options"; the summary; the table with its groups, totals and empty rows told
// apart; the footer. Frappe makes the filters, the table and the footer as before: here they are moved and marked only,
// so a report needs nothing of its own. (The Imogi Transport site's own file; ours: the search row on every report, and the
// last report's summary taken away.)
(() => {
	const QueryReport = frappe.views.QueryReport;
	if (!QueryReport || QueryReport.prototype._imf_modern) return;
	const proto = QueryReport.prototype;
	proto._imf_modern = true;

	const ROW_HEIGHT = 30; // (Frappe's own: 33. A report that sets its own keeps it)
	const GAP_HEIGHT = 8; // an empty row
	const UNITS = 4; // filters in the row, two that belong together counted as one
	const PAIRS = [
		["from_fiscal_year", "to_fiscal_year"],
		["period_start_date", "period_end_date"],
		["from_date", "to_date"],
		["start_date", "end_date"],
	];
	// what a report is about: in the row, before the others
	const FIRST = ["company", "filter_based_on", "periodicity", "selected_view", ...PAIRS.flat()];

	// seldom asked for: behind "Filter" before any other
	const LAST = ["finance_book", "presentation_currency", "cost_center", "business_model", "project", "branch", "cost_center_group"];

	const NUMBERS = ["Currency", "Float", "Int", "Percent"];

	const icon = (name) => frappe.utils.icon(name, "sm");
	const is_empty = (value) => value == null || value === "" || (Array.isArray(value) && !value.length);

	// ------------------------------------------------------------------ filters

	// without Frappe's own collapsing (General Ledger) and box for the checks: Filter and Options are for that
	const setup_filters = proto.setup_filters;
	proto.setup_filters = function () {
		const settings = this.report_settings || {};
		const { collapsible_filters, separate_check_filters } = settings;
		settings.collapsible_filters = settings.separate_check_filters = false;
		// (another report opened: the last one's figures do not stay above it when it has none of its own (empty, it is not shown), nor
		// its "Generate New Report" on one that needs none)
		this.$summary?.empty();
		this.page.clear_primary_action();
		this.primary_button = $(); // (else Frappe takes it to be there still, and never makes it again)
		let result;
		try {
			result = setup_filters.apply(this, arguments);
		} finally {
			Object.assign(settings, { collapsible_filters, separate_check_filters });
		}
		try {
			arrange(this);
		} catch (e) {
			console.error(e); // Frappe's own layout then
		}
		return result;
	};

	function arrange(report) {
		const $form = report.page.page_form;
		watch_buttons(report);
		$form.addClass("itr-form");
		if (!report.filters?.length) return;

		const checks = [];
		const fields = [];
		for (const f of report.filters) {
			if (!f.wrapper) continue;
			(f.df.fieldtype === "Check" ? checks : fields).push(f);
		}
		const by_name = Object.fromEntries(fields.map((f) => [f.df.fieldname, f]));

		// two filters that make one period: one unit, "Filter Based On" in front of it
		const units = [];
		const placed = new Set();
		const pairs = PAIRS.filter(([from, to]) => by_name[from] && by_name[to]);
		for (const f of fields) {
			if (placed.has(f)) continue;
			const name = f.df.fieldname;
			let members = [f];
			if (name === "filter_based_on") members.push(...pairs.flat().map((n) => by_name[n]));
			else members = pairs.find((pair) => pair.includes(name))?.map((n) => by_name[n]) || members;
			members.forEach((m) => placed.add(m));
			units.push(members);
		}

		const hidden = (unit) => unit.every((f) => f.df.hidden);
		const main = units.filter((u) => u.some((f) => f.df.reqd || FIRST.includes(f.df.fieldname)));
		const rest = units.filter((u) => !main.includes(u) && !hidden(u));
		const seldom = (u) => LAST.includes(u[0].df.fieldname);
		const next = [...rest.filter((u) => !seldom(u)), ...rest.filter(seldom)];
		const chosen = new Set([...main, ...next.slice(0, Math.max(0, UNITS - main.length))]);
		if (rest.filter((u) => !chosen.has(u)).length === 1) rest.forEach((u) => chosen.add(u));

		const $row = $('<div class="itr-filters"></div>');
		const $more = $('<div class="itr-fields"></div>');
		for (const unit of units) {
			const in_row = chosen.has(unit) || hidden(unit);
			let $into = in_row ? $row : $more;
			if (unit.length > 1) $into = $('<div class="itr-join"></div>').appendTo($into);
			for (const f of unit) {
				const $f = $(f.wrapper).removeClass("col-md-2").appendTo($into);
				$f.toggleClass("itr-to", pairs.some(([, to]) => to === f.df.fieldname));
				if (!in_row) $f.prepend($('<div class="itr-label"></div>').text(__(f.df.label, null, f.df.parent)));
			}
		}
		// (what a report puts there itself stays in front)
		const $side = $('<div class="itr-side"></div>');
		const more = units.filter((u) => !chosen.has(u) && !hidden(u)).flat();
		report._itr_menus = [];
		if (more.length) add_menu(report, $side, "list-filter", __("Filter"), $more, more);
		if (checks.length) {
			const $checks = $('<div class="itr-checks"></div>');
			checks.forEach((f) => $(f.wrapper).removeClass("col-md-2").appendTo($checks));
			add_menu(report, $side, "sliders-horizontal", __("Options"), $checks, checks);
		}
		$form.append($row);
		if ($side.children().length) $form.append($side);
		chevrons($form[0]);
		count(report);
	}

	function add_menu(report, $side, icon_name, label, $content, fields) {
		const $menu = $(`<div class="itr-menu">
			<button type="button" class="btn btn-default btn-sm itr-menu-button" aria-expanded="false">
				${icon(icon_name)}<span>${label}</span><span class="itr-count" hidden></span>${icon("chevron-down")}
			</button>
			<div class="itr-panel" hidden></div>
		</div>`);
		$menu.children(".itr-panel").append($content);
		// (Frappe's tooltip says the name that stands beside it here, and covers the next one)
		fields.forEach((f) => $(f.wrapper).tooltip("dispose"));
		$menu.children("button").on("click", () => toggle($menu, $menu.children(".itr-panel")[0].hidden));
		$side.append($menu);
		report._itr_menus.push({ $menu, fields });
	}

	function toggle($menu, open) {
		$menu.siblings(".itr-menu").each((i, other) => set_open($(other), false));
		set_open($menu, open);
	}

	function set_open($menu, open) {
		$menu.children(".itr-panel")[0].hidden = !open;
		$menu.children("button").attr("aria-expanded", open ? "true" : "false");
	}

	const close_all = () => $(".itr-menu").each((i, menu) => set_open($(menu), false));

	// a click elsewhere closes them (the calendar, and a dialog opened from a filter, are drawn elsewhere on the page)
	document.addEventListener("mousedown", (e) => {
		if (!e.target.closest?.(".itr-menu, .datepickers-container, .datepicker, .modal, .tooltip")) close_all();
	});
	document.addEventListener("keydown", (e) => {
		if (e.key === "Escape" && !document.querySelector(".modal.show")) close_all();
	});

	// how many of the filters behind a button are set: what narrows the report is never out of sight
	function count(report) {
		for (const { $menu, fields } of report._itr_menus || []) {
			const set = fields.filter((f) => {
				if (f.df.hidden_due_to_dependency || f.df.hidden) return false;
				const value = f.get_value();
				if (f.df.fieldtype === "Check") return cint(value) !== cint(f.df.default);
				return !is_empty(value) && value !== f.df.default;
			}).length;
			const $count = $menu.find(".itr-count");
			$count.text(set || "")[0].hidden = !set;
		}
	}

	const refresh = proto.refresh;
	proto.refresh = function () {
		try {
			count(this);
		} catch (e) {
			console.error(e);
		}
		return refresh.apply(this, arguments);
	};

	// one arrow down for every menu, not Frappe's up and down
	function chevrons(element) {
		for (const use of element.querySelectorAll('use[href="#icon-select"]')) use.setAttribute("href", "#icon-chevron-down");
	}

	function watch_buttons(report) {
		const actions = report.page.wrapper.find(".page-actions")[0];
		if (!actions || actions._itr_watch) return;
		actions._itr_watch = new MutationObserver(() => chevrons(actions));
		actions._itr_watch.observe(actions, { childList: true, subtree: true });
		chevrons(actions);
	}

	// ------------------------------------------------------------------ the table

	const render_datatable = proto.render_datatable;
	proto.render_datatable = function () {
		const settings = this.report_settings;
		if (settings && !settings._itr) {
			settings._itr = true;
			const own = settings.get_datatable_options;
			settings.get_datatable_options = function (options) {
				options = (own && own.call(this, options)) || options;
				if (options.cellHeight === 33) options.cellHeight = ROW_HEIGHT;
				options._itr = true;
				options.inlineFilters = true; // (the search row: always, also on a report that leaves it out; user 2026-12-31)
				return options;
			};
		}
		patch(window.DataTable);
		try {
			widen(this);
		} catch (e) {
			console.error(e); // the widths of the report then
		}
		const result = render_datatable.apply(this, arguments);
		const datatable = this.datatable;
		if (datatable) {
			this.$report.toggleClass("itr-serial", datatable.options.serialNoColumn !== false);
			// after the columns have their width (report_fit_width.js)
			requestAnimationFrame(() => {
				if (this.datatable !== datatable || !datatable.header) return;
				placeholders(datatable);
				datatable.style.setBodyStyle();
			});
		}
		return result;
	};

	// a column as wide as its name and its longest value, so none is cut (a long text up to 320px): widened only. By the
	// longest text, or the largest and smallest amount, of a column: a report of many rows is not measured whole
	const context = document.createElement("canvas").getContext("2d");
	function widen(report) {
		context.font = `650 12px ${getComputedStyle(report.$report[0]).fontFamily}`;
		const measure = (text) => context.measureText(text).width + text.length * 0.5; // (the table's digits are wider)
		const rows = report.data || [];
		(report.columns || []).forEach((column, index) => {
			if (column.hidden || column.fieldtype === "Check") return;
			const tree = report.tree_report && !index;
			const number = NUMBERS.includes(column.fieldtype);
			let need = measure(String(column.name || "")) + 20;
			let longest = "";
			let deepest = 0;
			let largest = null;
			let smallest = null;
			for (const row of rows) {
				const value = row[column.fieldname];
				if (is_empty(value)) continue;
				if (typeof value === "number") {
					if (!largest || value > largest[column.fieldname]) largest = row;
					if (!smallest || value < smallest[column.fieldname]) smallest = row;
				} else if (typeof value === "string" && !value.includes("<")) {
					if (tree) deepest = Math.max(deepest, cint(row.indent));
					// (as the cell shows it: an item or an employee has its name after the code)
					const shown = String((column.fieldtype === "Link" && frappe.form.link_formatters?.[column.options]?.(value, row, column)) || value);
					if (shown.length > longest.length) longest = shown;
				}
			}
			// (an empty column counts as one of numbers for DataTable: its name to the right)
			if (!number && !column.align && !longest && !largest) column.align = "left";
			if (longest && !number) {
				if (column.fieldtype === "Date") longest = frappe.datetime.str_to_user(longest) || longest;
				// (the name of an account or a warehouse shows whole; only a longer text, a list of accounts or a remark, stops at 320)
				const whole = measure(longest) + 24 + (tree ? 24 + deepest * 20 : 0);
				need = Math.max(need, whole <= 460 ? whole : 320);
			}
			if (number) {
				for (const row of [largest, smallest]) {
					if (!row) continue;
					// (a column that shows its amounts its own way says so: a financial statement's whole ones, a report with `itr_whole`)
					const whole = report.report_settings?.itr_whole && column.fieldtype === "Currency";
					const text = column.itr_text ? column.itr_text(row[column.fieldname]) : whole ? format_number(row[column.fieldname], null, 0) : frappe.format(row[column.fieldname], column, { only_value: true }, row);
					need = Math.max(need, measure(String(text).replace(/<[^>]*>/g, "")) + 28);
				}
			}
			if (cint(column.width) < need && !(tree && column.itr_fixed)) column.width = Math.ceil(need);
		});
	}

	function patch(DataTable) {
		if (!DataTable || DataTable.prototype._itr) return;
		DataTable.prototype._itr = true;
		const initialize = DataTable.prototype.initializeComponents;
		DataTable.prototype.initializeComponents = function () {
			const result = initialize.apply(this, arguments);
			if (this.options._itr) dress(this);
			return result;
		};
	}

	const data_of = (datatable, index) => datatable.datamanager.data?.[index];

	const first_column = (datatable) => datatable.datamanager.getColumns().find((c) => !["_rowIndex", "_checkbox"].includes(c.id));

	// nothing in it; in a tree (a financial statement) also a row without a name, its amounts 0
	function is_blank(datatable, d) {
		if (!d || Array.isArray(d)) return false;
		const named = datatable.options.treeView && [d.account, d.account_name, d.section_name, d[first_column(datatable)?.id]];
		if (named && !named.every(is_empty)) return false;
		return Object.keys(d).every(
			(key) => key === "indent" || key[0] === "_" || is_empty(d[key]) || (named && (!d[key] || typeof d[key] !== "number"))
		);
	}

	const TOTAL = /^'?\s*(grand total|total|opening|closing)\b/i;
	function is_total(datatable, d) {
		const name = d.account_name || d.account || d[first_column(datatable)?.id];
		if (typeof name !== "string") return false;
		// "Opening" and "Closing" only as the ledger writes them, in quotes: else it may be a name
		return TOTAL.test(name) && (/^'/.test(name) || /^\s*(grand )?total\b/i.test(name));
	}

	function row_class(datatable, meta) {
		const d = data_of(datatable, meta.rowIndex);
		if (!d) return "";
		if (is_blank(datatable, d)) return "itr-blank";
		if (is_total(datatable, d)) {
			let last = datatable.datamanager.data.length - 1;
			while (last > 0 && is_blank(datatable, datatable.datamanager.data[last])) last--;
			return meta.rowIndex === last ? "itr-grand" : "itr-total";
		}
		if (d.warn_if_negative && /^'/.test(d.account_name || d.account || "")) return "itr-result";
		return datatable.options.treeView && !meta.indent && meta.isLeaf === false ? "itr-group" : "";
	}

	function dress(datatable) {
		const { rowmanager, cellmanager, bodyRenderer, style } = datatable;

		// the rows end where the header does: DataTable makes the body 10px wider than its rows, past the table's edge
		const set_body_style = style.setBodyStyle;
		style.setBodyStyle = function () {
			const result = set_body_style.apply(this, arguments);
			const room = this.datatableWrapper.clientWidth;
			if (parseFloat(this.bodyScrollable.style.width) > room) this.bodyScrollable.style.width = `${room}px`;
			return result;
		};

		const row_html = rowmanager.getRowHTML;
		rowmanager.getRowHTML = function (row, props) {
			const html = row_html.call(this, row, props);
			if (props.isHeader || props.isFilter || props.isTotalRow) return html;
			const name = row_class(datatable, props);
			return name ? html.replace('class="dt-row ', `class="dt-row ${name} `) : html;
		};

		// an amount below zero in red; a result above it in green
		const cell_html = cellmanager.getCellHTML;
		cellmanager.getCellHTML = function (cell) {
			const html = cell_html.call(this, cell);
			const value = cell.content;
			if (typeof value !== "number" || !value || cell.isHeader || cell.isFilter || cell.isTotalRow) return html;
			const column = cell.column || datatable.datamanager.getColumn(cell.colIndex);
			if (column?.fieldtype !== "Currency") return html;
			let name = value < 0 ? "itr-minus" : "";
			if (value > 0) {
				const d = data_of(datatable, cell.rowIndex);
				if (d?.warn_if_negative && !is_total(datatable, d)) name = "itr-plus";
			}
			return name ? html.replace('class="dt-cell ', `class="dt-cell ${name} `) : html;
		};

		// an empty row between two parts: a narrow gap (the table draws rows of different heights when given a list)
		const render_rows = bodyRenderer.renderRows;
		const draw = function (rows) {
			const height = this.options.cellHeight;
			const shown = new Set(rows.map((row) => row.meta.rowIndex));
			const heights = this.datamanager.rowViewOrder
				.filter((index) => shown.has(index))
				.map((index) => (is_blank(datatable, data_of(datatable, index)) ? GAP_HEIGHT : height));
			if (!heights.includes(GAP_HEIGHT)) return render_rows.call(this, rows);
			this.options.cellHeight = heights;
			try {
				return render_rows.call(this, rows);
			} finally {
				this.options.cellHeight = height;
			}
		};
		// fewer or more rows (a group closed, a filter typed): the table as high as they are, no gap under it and no
		// scrollbar for nothing. Its full height first: it draws as many rows as fit in it
		bodyRenderer.renderRows = function (rows) {
			const again = !!this.hyperlist;
			if (again) this.bodyScrollable.style.height = "";
			const result = draw.call(this, rows);
			if (again) style.setBodyStyle();
			return result;
		};
	}

	// what a column's own filter is for, where its column has the room to say it whole
	function placeholders(datatable) {
		if (!datatable.header) return;
		for (const input of datatable.header.querySelectorAll(".dt-filter:not([disabled])")) {
			const column = datatable.datamanager.getColumn(cint(input.dataset.colIndex));
			const name = String(column?.name || "").trim();
			if (!name) continue;
			const text = NUMBERS.includes(column.fieldtype) ? __("Filter nilai {0}", [name]) : __("Filter {0}", [name.toLowerCase()]);
			input.placeholder = text.length * 6 + 30 < cint(column.width) ? text : __("Filter");
		}
	}

	// ------------------------------------------------------------------ the footer

	const show_footer_message = proto.show_footer_message;
	proto.show_footer_message = function () {
		const result = show_footer_message.apply(this, arguments);
		const $footer = this.$report_footer;
		if (!$footer) return result;
		$footer.find("[data-action=collapse_all_rows]").prepend(icon("chevrons-up"));
		$footer.find("[data-action=expand_all_rows]").prepend(icon("chevrons-down"));
		const $line = $('<div class="itr-foot"></div>');
		if (this.datatable && this.datatable.options.inlineFilters !== false) {
			$line.append($("<span></span>").text(__("For comparison, use >5, <10 or =324. For ranges, use 5:10.")));
		}
		$line.append('<span class="itr-when"></span>');
		$line.append($("<span></span>").text(__("Execution Time: {0} sec", [this.execution_time || 0.1])));
		$footer.children(":not(.tree-footer)").remove();
		$footer.append($line);
		return result;
	};

	// how old the figures are: in the footer, not a line that pushes the table down a minute later. A report prepared
	// before, or a snapshot, keeps it above the table: there it matters
	const show_status = proto.show_status;
	proto.show_status = function () {
		const $when = this.$report_footer?.find(".itr-when");
		if (this.prepared_report || this.snapshot_report || !this.refreshed_at || !$when?.is(":visible")) {
			return show_status.apply(this, arguments);
		}
		$when.html(`<i></i>${__("Report generated {0}", [frappe.datetime.comment_when(this.refreshed_at)])}`);
	};
})();
