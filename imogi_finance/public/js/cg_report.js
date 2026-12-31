// The CG and Accrual reports (CG Aging, CG Reconciliation, Accrual Aging, Accrual Reconciliation: included by each), as on the Imogi
// Transport site: no row numbers nor tree arrows (their levels are drawn by the formatters), the figures above in whole rupiah.
// Everything else is report_modern.js, as for every report.
function imf_minimal_report(name, settings) {
	const here = () => document.body.dataset.route === `query-report/${name}`;
	frappe.query_reports[name] = {
		...settings,
		itr_whole: true,
		get_datatable_options(datatable) {
			return Object.assign(datatable, { serialNoColumn: false, layout: "fixed", treeView: false });
		},
		onload(report) {
			imf_minimal_figures(report, here);
		},
		after_datatable_render(datatable) {
			// (Frappe turns the arrows on again with each refresh; another report on the same table keeps its own)
			let tree = datatable.options.treeView;
			Object.defineProperty(datatable.options, "treeView", { configurable: true, get: () => tree && !here(), set: (on) => (tree = on) });
		},
	};
}

// (a figure in rupiah without its ",00")
function imf_minimal_figures(report, here) {
	const summary = report.$summary?.get(0);
	if (!summary) return;
	summary._imf_here = here;
	const whole = () => {
		if (!summary._imf_here()) return;
		for (const value of summary.querySelectorAll(".summary-value")) {
			const text = value.textContent.trim();
			if (/,00$/.test(text)) value.textContent = text.replace(/,00$/, "");
		}
	};
	whole();
	if (summary._imf_whole) return;
	summary._imf_whole = new MutationObserver(whole);
	summary._imf_whole.observe(summary, { childList: true, subtree: true });
}
