// ERPNext's Budget Variance Report as Budget Control shows it, without changing ERPNext's file: its settings
// (frappe.query_reports[...], set when its script loads) taken as they are set and extended:
// - the chart by month by default (a trend, not two bars), its months by their names ("Jan", not "(Jan) 2026"),
//   each bar's amount on it ("1,66 M"), the full rupiah on hover;
// - the table one screen wide, never scrolled sideways: by month (or quarter) only its totals (the months are
//   the chart's), by year its year; amounts whole (no ",000"), a variance below zero red (over budget), cost
//   centers and accounts by their names (the full ones on hover), no row numbers and no filter row;
// - its look (chart motion, header tint, row hover, the From / To of the years): auto_trust.bundle.css.
(() => {
	const NAME = "Budget Variance Report";
	const AMOUNT = /^(budget|actual|variance|total)_/;
	// a period's column ("Budget (Jan) 2026"): by month or quarter, the table shows the totals only
	const PERIOD = /^(budget|actual|variance)_/;
	frappe.provide("frappe.query_reports");

	let settings;
	Object.defineProperty(frappe.query_reports, NAME, {
		configurable: true,
		enumerable: true,
		get: () => settings,
		set: (value) => (settings = value && !value._imf ? extend(value) : value),
	});

	function extend(base) {
		const period = (base.filters || []).find((filter) => filter.fieldname === "period");
		if (period) period.default = "Monthly";
		return Object.assign(base, {
			_imf: true,
			onload(report) {
				report.page.wrapper.addClass("imf-bv-page");
				// the period columns hidden from the table before it is drawn (Frappe leaves out hidden ones);
				// the chart reads them from the data still
				const render_datatable = report.render_datatable.bind(report);
				report.render_datatable = (...args) => {
					(report.columns || []).forEach((column) => {
						column.hidden = PERIOD.test(column.fieldname || "") && /\(/.test(column.label || "") ? 1 : column.hidden;
					});
					return render_datatable(...args);
				};
				// the amounts on the bars, again whenever the chart is drawn (a run, a resize)
				const render_chart = report.render_chart.bind(report);
				report.render_chart = (...args) => {
					const result = render_chart(...args);
					bar_values(report);
					return result;
				};
			},
			formatter(value, row, column, data, default_formatter) {
				const fieldname = column.fieldname || "";
				if (data && AMOUNT.test(fieldname) && fieldname !== "budget_against") {
					const amount = flt(value);
					const over = fieldname.includes("variance") && amount < 0;
					return `<div style="text-align: right" class="${over ? "text-danger" : ""}">${format_number(amount, null, 0)}</div>`;
				}
				if (data && ["budget_against", "account"].includes(fieldname) && value) {
					const shown = fieldname === "account" ? short_account(value) : short_name(value);
					return `<span title="${frappe.utils.escape_html(value)}">${frappe.utils.escape_html(shown)}</span>`;
				}
				return default_formatter(value, row, column, data);
			},
			get_chart_data(columns, result) {
				return chart(columns, result);
			},
			get_datatable_options(options) {
				return Object.assign(options, { serialNoColumn: false, inlineFilters: false, layout: "fixed" });
			},
			after_datatable_render(datatable) {
				arrange(datatable);
				const area = datatable.wrapper;
				if (!area || area._imf_fit_observer) return;
				let timer;
				area._imf_fit_observer = new ResizeObserver(() => {
					clearTimeout(timer);
					timer = setTimeout(() => arrange(frappe.query_report.datatable), 80);
				});
				area._imf_fit_observer.observe(area);
			},
		});
	}

	const short_name = (value) => String(value).replace(/ - [^-]+$/, "");
	const short_account = (value) => short_name(value).replace(/^[\d.]+ - /, "");
	const years = () => {
		const report = frappe.query_report;
		return report?.get_filter_value("from_fiscal_year") !== report?.get_filter_value("to_fiscal_year");
	};
	// "Budget (Jan) 2026" -> "Jan" (with its year when the report spans years); "Budget 2026" -> "2026"
	function period_of(label) {
		const match = String(label).match(/\(([^)]+)\)\s*(\S+)?$/);
		if (!match) return String(label).replace(/^\S+\s*/, "");
		return years() && match[2] ? `${match[1]} ${match[2]}` : match[1];
	}

	// Budget and Actual of each period (as ERPNext's own chart: all rows summed), by the period's name
	function chart(columns, result) {
		const of = (prefix) => columns.filter((column) => column.fieldname?.startsWith(prefix) && column.fieldname !== "budget_against");
		const budget = of("budget_");
		const actual = of("actual_");
		if (!budget.length || !actual.length) return null;
		const rows = (result || []).filter((row) => row && !Array.isArray(row));
		const sum = (column) => rows.reduce((total, row) => total + flt(row[column.fieldname]), 0);
		const currency = frappe.boot.sysdefaults.currency;
		return {
			data: {
				labels: budget.map((column) => period_of(column.label)),
				datasets: [
					{ name: __("Budget"), chartType: "bar", values: budget.map(sum) },
					{ name: __("Actual Expense"), chartType: "bar", values: actual.map(sum) },
				],
			},
			type: "bar",
			colors: ["#93c5fd", "#2563eb"],
			barOptions: { spaceRatio: 0.35 },
			axisOptions: { shortenYAxisNumbers: 1, xIsSeries: 0 },
			tooltipOptions: { formatTooltipY: (value) => format_currency(value, currency, 0) },
			height: 280,
		};
	}

	// the table as wide as its area: each column grows in proportion to its own width
	function arrange(datatable) {
		if (!datatable?.wrapper) return;
		const columns = datatable.getColumns().filter((column) => !["_rowIndex", "_checkbox"].includes(column.id));
		columns.forEach((column) => {
			const fieldname = column.docfield?.fieldname || column.id || "";
			column._imf_base ||= fieldname === "budget_against" ? 200 : fieldname === "account" ? 290 : 150;
		});
		const base = columns.reduce((sum, column) => sum + column._imf_base, 0);
		const room = datatable.wrapper.clientWidth - columns.length - 32;
		const scale = Math.max(1, room / base);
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

	// each bar's amount, short as the axis has it ("1,66 B" billions, "416,7 M" millions), inside its top: along
	// a narrow bar (no two labels overlap, however close the bars), across a wide one; white on the dark bar,
	// dark on the light one; a bar too short for its label left without; drawn again whenever Frappe draws the
	// chart anew
	function short_amount(value) {
		const amount = Math.abs(flt(value));
		if (amount >= 1e9) return `${format_number(value / 1e9, null, 2)} B`;
		if (amount >= 1e6) return `${format_number(value / 1e6, null, 1)} M`;
		return format_number(value, null, 0);
	}

	function bar_values(report) {
		const box = report.$chart?.[0];
		if (!box) return;
		const draw = () => {
			const svg = box.querySelector("svg.frappe-chart");
			const area = svg?.querySelector(".chart-draw-area");
			const values = report.chart_options?.data?.datasets?.map((dataset) => dataset.values) || [];
			if (!area || !values.length) return;
			area.querySelector(".imf-bar-values")?.remove();
			const layer = document.createElementNS("http://www.w3.org/2000/svg", "g");
			layer.setAttribute("class", "imf-bar-values");
			svg.querySelectorAll(".dataset-units.dataset-bars").forEach((group) => {
				const dataset = +(group.getAttribute("class").match(/dataset-(\d+)/) || [])[1];
				group.querySelectorAll("rect.bar").forEach((bar) => {
					const value = values[dataset]?.[+bar.dataset.pointIndex];
					const width = +bar.getAttribute("width");
					const x = +bar.getAttribute("x") + width / 2;
					const y = +bar.getAttribute("y");
					const across = width >= 64;
					if (!value || +bar.getAttribute("height") < (across ? 22 : 44)) return;
					const text = document.createElementNS("http://www.w3.org/2000/svg", "text");
					text.setAttribute("class", `imf-bar-value imf-bar-value-${dataset}`);
					text.setAttribute("transform", across ? `translate(${x}, ${y + 14})` : `translate(${x}, ${y + 6}) rotate(-90)`);
					text.setAttribute("text-anchor", across ? "middle" : "end");
					text.setAttribute("dominant-baseline", "central");
					text.textContent = short_amount(value);
					layer.appendChild(text);
				});
			});
			area.appendChild(layer);
		};
		draw();
		// (Frappe draws the chart anew on a resize: drawn again once it has; its own labels ignored)
		if (box._imf_values_observer) return;
		let timer;
		box._imf_values_observer = new MutationObserver((records) => {
			const ours = (node) => node.nodeType !== 1 || node.closest?.(".imf-bar-values") || node.classList?.contains("imf-bar-values");
			if (records.every((record) => [...record.addedNodes, ...record.removedNodes].every(ours))) return;
			clearTimeout(timer);
			timer = setTimeout(draw, 30);
		});
		box._imf_values_observer.observe(box, { childList: true, subtree: true });
	}
})();
