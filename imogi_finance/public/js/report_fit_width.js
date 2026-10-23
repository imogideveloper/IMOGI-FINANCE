// Financial statements: when their columns are narrower than the page (e.g. a Yearly Profit and Loss, one
// period column), they are widened into the free room so account names and amounts aren't cut: the Account
// column up to MAX_ACCOUNT_WIDTH, then the amount columns, each up to MAX_AMOUNT_WIDTH (wider, an amount ends
// up far from its account). With more columns than fit, nothing changes (the table scrolls sideways).
(() => {
	const QueryReport = frappe.views.QueryReport;
	if (!QueryReport || QueryReport.prototype._imf_fit_width) return;
	QueryReport.prototype._imf_fit_width = true;

	const REPORTS = [
		"Profit and Loss Statement",
		"Balance Sheet",
		"Cash Flow",
		"Profit and Loss per Cost Center",
	];
	const ROW_INDEX_WIDTH = 60; // row number column, plus some room for the borders / scrollbar
	const MAX_ACCOUNT_WIDTH = 500;
	const MAX_AMOUNT_WIDTH = 320;

	const render_datatable = QueryReport.prototype.render_datatable;
	QueryReport.prototype.render_datatable = function () {
		if (REPORTS.includes(this.report_name)) fit_columns(this);
		return render_datatable.apply(this, arguments);
	};

	function fit_columns(report) {
		const columns = report.columns.filter((col) => !col.hidden);
		if (columns.length < 2) return;
		// the width set by the report, kept apart: columns are reused when the datatable is drawn again
		columns.forEach((col) => (col._at_width ??= cint(col.width) || 120));

		const used = columns.reduce((sum, col) => sum + col._at_width, ROW_INDEX_WIDTH);
		let extra = Math.max(0, report.page.main.width() - used);

		const [first, ...rest] = columns;
		const first_extra = Math.min(extra, Math.max(0, MAX_ACCOUNT_WIDTH - first._at_width));
		first.width = first._at_width + first_extra;
		extra -= first_extra;
		rest.forEach(
			(col) =>
				(col.width = Math.max(col._at_width, Math.min(MAX_AMOUNT_WIDTH, col._at_width + Math.floor(extra / rest.length))))
		);
	}
})();
