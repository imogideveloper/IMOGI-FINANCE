// Query reports: the table spans the page instead of stopping partway across it and leaving the right of
// the screen blank. Frappe draws the datatable with `layout: "fixed"` (views/reports/query_report.js), so
// every column keeps the width its report asked for however wide the window is — ERPNext's financial
// statements ask for 300 for the account column and 150 per period, which on a wide screen ends the table
// barely past the middle. The room left over is measured after the draw and shared out over the columns.
//
// Shared out in proportion to each column's own width, so the columns that hold the long text (an account
// name, a description) take most of it and a narrow number column is not blown up to the same size. The row
// number and checkbox columns are chrome and stay as they are.
//
// A report whose columns already come to more than the page is left alone: there is nothing to share, and it
// keeps scrolling sideways as before. The base widths are remembered per column, so this is the same answer
// however often it runs — on every redraw, and on a window resize in either direction.
(() => {
	const QueryReport = frappe.views.QueryReport;
	if (!QueryReport || QueryReport.prototype._imf_fit_width) return;
	QueryReport.prototype._imf_fit_width = true;

	const MIN_SLACK = 8; // a few pixels are not worth redrawing for
	const BODY_PADDING = 2; // the table's border (the body never wider than the table: report_modern.js)
	const CHROME = ["_rowIndex", "_checkbox"];

	function fit_width(report) {
		const datatable = report && report.datatable;
		if (!datatable || !datatable.datamanager || !report.$report || !report.$report.length) return;

		const columns = datatable.datamanager.getColumns().filter((col) => !col.hidden);
		const flexible = columns.filter((col) => !CHROME.includes(col.id));
		if (!flexible.length) return;

		// the width the report asked for, kept apart from the width we end up setting, so a second run
		// grows the same columns from the same starting point instead of from its own result
		flexible.forEach((col) => (col._imf_base ??= cint(col.width) || 0));
		const used = columns.reduce(
			(sum, col) => sum + (CHROME.includes(col.id) ? cint(col.width) || 0 : col._imf_base),
			0
		);

		// a vertical scrollbar eats into the room the table has to draw in. Filling the page without allowing
		// for it would only trade the blank strip on the right for a horizontal scrollbar under the table.
		const body = report.$report.find(".dt-scrollable").get(0);
		const scrollbar = body && body.scrollHeight > body.clientHeight ? body.offsetWidth - body.clientWidth : 0;
		const slack = Math.floor(report.$report.width() - used - scrollbar - BODY_PADDING);

		const base_total = flexible.reduce((sum, col) => sum + col._imf_base, 0);
		if (!base_total) return;
		if (slack < MIN_SLACK) {
			// the window may have been made narrower: put the columns back rather than leave them wide
			if (flexible.some((col) => cint(col.width) !== col._imf_base)) {
				flexible.forEach((col) => datatable.datamanager.updateColumn(col.colIndex, { width: col._imf_base }));
				apply(datatable);
			}
			return;
		}

		let given = 0;
		flexible.forEach((col, i) => {
			// the last column takes the rounding remainder, so the table ends exactly at the page edge
			const share =
				i === flexible.length - 1 ? slack - given : Math.floor((slack * col._imf_base) / base_total);
			given += share;
			datatable.datamanager.updateColumn(col.colIndex, { width: col._imf_base + share });
		});
		apply(datatable);

		// the cells' borders take fractions of a pixel each: more columns, more of them. What is over comes off the last
		const row = body && body.querySelector(".dt-row");
		const over = row ? Math.ceil(row.getBoundingClientRect().width - body.getBoundingClientRect().width + scrollbar) : 0;
		if (over > 0 && over < 40) {
			const last = flexible[flexible.length - 1];
			datatable.datamanager.updateColumn(last.colIndex, { width: cint(last.width) - over });
			apply(datatable);
		}
	}

	// the sequence frappe-datatable itself runs after a column is dragged wider (columnmanager.js): the
	// header cells, the body cells, the sticky columns — and then setBodyStyle, which resizes .dt-scrollable
	// to the new row width. Leaving that last one out is what made the header stretch while the body stayed
	// at its old width and grew a horizontal scrollbar.
	function apply(datatable) {
		datatable.style.refreshColumnWidth();
		datatable.style.setBodyStyle();
	}

	function fit_soon(report) {
		// after the browser has laid the table out: the scrollbar probe needs real geometry
		requestAnimationFrame(() => {
			try {
				fit_width(report);
			} catch (e) {
				console.error(e); // a measure gone wrong leaves Frappe's widths, not a broken report
			}
		});
	}

	// The page grows when the sidebar is collapsed and shrinks when it opens again, with no window resize
	// to go with it, so watching the report's own box is what keeps the table in step with the room it has.
	// Our own work moves the columns inside that box and never the box itself, so this cannot feed itself.
	function watch(report) {
		if (report._imf_fit_observer || typeof ResizeObserver === "undefined") return;
		let pending = null;
		report._imf_fit_observer = new ResizeObserver(() => {
			clearTimeout(pending);
			// the sidebar slides open and shut, so the width arrives in steps: let it settle first
			pending = setTimeout(() => fit_soon(report), 150);
		});
		report._imf_fit_observer.observe(report.$report[0]);
	}

	const render_datatable = QueryReport.prototype.render_datatable;
	QueryReport.prototype.render_datatable = function () {
		const result = render_datatable.apply(this, arguments);
		try {
			watch(this);
		} catch (e) {
			console.error(e);
		}
		fit_soon(this);
		return result;
	};

	// the datatable only watches the window in its "fluid" layout, so the refit on resize is ours to do.
	// Kept beside the observer above as the fallback where ResizeObserver is missing; refitting is the
	// same answer however often it runs, so the two overlapping costs nothing.
	let pending = null;
	$(window).on("resize.imf_fit_width", () => {
		clearTimeout(pending);
		pending = setTimeout(() => fit_soon(frappe.query_report), 250);
	});
})();
