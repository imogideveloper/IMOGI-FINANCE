// Financial statements: the chart above the table is hidden until asked for, with a "Show Chart" / "Hide
// Chart" button in the report's toolbar. The choice is remembered per report in this browser.
(() => {
	const QueryReport = frappe.views.QueryReport;
	if (!QueryReport || QueryReport.prototype._imf_chart_toggle) return;
	QueryReport.prototype._imf_chart_toggle = true;

	const REPORTS = ["Profit and Loss Statement", "Balance Sheet", "Cash Flow"];
	const storage_key = (report) => `imogi_finance:show_chart:${report}`;

	const is_shown = (report) => {
		try {
			return localStorage.getItem(storage_key(report)) === "1";
		} catch (e) {
			return false;
		}
	};

	const set_shown = (report, shown) => {
		try {
			localStorage.setItem(storage_key(report), shown ? "1" : "0");
		} catch (e) {
			// private window / blocked storage: the choice lasts until the page is left
		}
	};

	function apply(report) {
		if (!REPORTS.includes(report.report_name) || !report.chart_options) return;
		const shown = report._at_chart_shown ?? is_shown(report.report_name);
		report.$chart.toggle(shown);

		report._at_chart_button?.remove();
		report._at_chart_button = report.page.add_inner_button(
			shown ? __("Hide Chart") : __("Show Chart"),
			() => {
				report._at_chart_shown = !shown;
				set_shown(report.report_name, !shown);
				// drawn while hidden it has no width: draw it again once shown
				if (!shown) render_chart.call(report, report.chart_options);
				apply(report);
			}
		);
	}

	const render_chart = QueryReport.prototype.render_chart;
	QueryReport.prototype.render_chart = function (options) {
		render_chart.call(this, options);
		apply(this);
	};

	// shown again with the table on every refresh
	const toggle_report = QueryReport.prototype.toggle_report;
	QueryReport.prototype.toggle_report = function (flag) {
		toggle_report.call(this, flag);
		if (flag) apply(this);
	};
})();
