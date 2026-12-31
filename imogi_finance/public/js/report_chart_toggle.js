// Every report with a chart: the chart above the table is hidden until asked for, with a "Show Chart" / "Hide Chart"
// button in the report's toolbar. The choice is remembered per report in this browser. A hidden chart is not drawn.
(() => {
	const QueryReport = frappe.views.QueryReport;
	if (!QueryReport || QueryReport.prototype._imf_chart_toggle) return;
	QueryReport.prototype._imf_chart_toggle = true;

	const storage_key = (report) => `imogi_finance:show_chart:${report}`;
	const chosen = {}; // of this visit, also where the browser's storage is blocked

	const is_shown = (name) => {
		if (name in chosen) return chosen[name];
		try {
			return localStorage.getItem(storage_key(name)) === "1";
		} catch (e) {
			return false;
		}
	};

	const set_shown = (name, shown) => {
		chosen[name] = shown;
		try {
			localStorage.setItem(storage_key(name), shown ? "1" : "0");
		} catch (e) {
			// private window / blocked storage: the choice lasts until the page is left
		}
	};

	function apply(report) {
		report._at_chart_button?.remove();
		report._at_chart_button = null;
		const shown = !!report._at_chart && is_shown(report.report_name);
		report.$chart.toggle(shown);
		if (!report._at_chart) return;

		report._at_chart_button = report.page.add_inner_button(shown ? __("Hide Chart") : __("Show Chart"), () => {
			if (!report._at_chart) return; // (a run that failed)
			set_shown(report.report_name, !shown);
			// (the report's own render_chart: one may add to it, as Budget Variance does)
			if (shown) apply(report);
			else report.render_chart(report._at_chart);
		});
		report._at_chart_button.prepend(frappe.utils.icon("chart-no-axes-column", "sm"));
	}

	const render_chart = QueryReport.prototype.render_chart;
	QueryReport.prototype.render_chart = function (options) {
		// one just made with Actions > Set Chart: shown, without remembering it
		if (options !== this.chart_options && options !== this._at_chart) chosen[this.report_name] = true;
		this._at_chart = options;
		if (is_shown(this.report_name)) render_chart.call(this, options);
		else this.$chart.empty();
		apply(this);
	};

	// a run of the report starts: the chart of the one before is not its chart. At its end (the footer is written, with
	// or without rows) one without a chart has no button either
	const toggle_report = QueryReport.prototype.toggle_report;
	QueryReport.prototype.toggle_report = function (flag) {
		if (!flag) this._at_chart = null;
		return toggle_report.apply(this, arguments);
	};
	const show_footer_message = QueryReport.prototype.show_footer_message;
	QueryReport.prototype.show_footer_message = function () {
		if (!this._at_chart) apply(this);
		return show_footer_message.apply(this, arguments);
	};
})();
