// Query reports: the filter fields on the left, the check boxes in their own box on the right, instead of
// all in one wrapping row with the checks among the fields. The filters are moved into two boxes once Frappe
// has made them (styled in imogi_finance.bundle.css); setup_filters empties the form first, boxes included.
//
// The checks wrap across their box in two even columns, so a report with many of them (Trial Balance has
// seven, Accounts Receivable nine) makes a block about as tall as the fields beside it. One fixed column of
// 240px stacked them all and left half the filter area blank next to them.
(() => {
	const QueryReport = frappe.views.QueryReport;
	if (!QueryReport || QueryReport.prototype._imf_filter_layout) return;
	QueryReport.prototype._imf_filter_layout = true;

	const STYLE_ID = "imf-filter-layout-style";

	// injected rather than added to public/css/imogi_finance.bundle.css, which is a built bundle and would
	// need `bench build` on top of the restart a JS change already needs. Same specificity as the rules it
	// replaces there, and later in the document, so it wins.
	function inject_style() {
		if (document.getElementById(STYLE_ID)) return;
		const style = document.createElement("style");
		style.id = STYLE_ID;
		style.textContent = `
			@media (min-width: 992px) {
				/* as wide as the checks need, up to a share of the row: a report with two of them must
				   not hold back half the row from the fields, and one with nine must not crowd them */
				#page-query-report .page-form.at-filter-split > .at-filter-checks {
					flex: 0 1 auto;
					width: auto;
					max-width: 42%;
				}

				/* a report that sets separate_check_filters (Trial Balance, General Ledger) puts every
				   Check inside one .check-filter-area; the rest leave them as plain controls. Whichever
				   holds them does the wrapping. */
				#page-query-report .page-form.at-filter-split > .at-filter-checks:has(> .check-filter-area) {
					display: block;
				}
				#page-query-report .page-form.at-filter-split > .at-filter-checks > .check-filter-area {
					width: 100%;
				}

				/* a row that wraps: the checks run across and drop to the next line when the box is
				   full. Wrapping on width rather than on height is what keeps them inside the box —
				   a column that wraps at a set height decides its number of columns from that height
				   alone, so enough checks make it wider than the room it was given and it spills over
				   the fields beside it. Flex rather than a grid because Frappe writes display:flex
				   straight onto .check-filter-area when it shows the filters (query_report.js), and an
				   inline style beats a stylesheet's display — flex-flow it never touches. */
				#page-query-report .page-form.at-filter-split > .at-filter-checks > .check-filter-area,
				#page-query-report .page-form.at-filter-split > .at-filter-checks:not(:has(> .check-filter-area)) {
					display: flex;
					flex-flow: row wrap;
					align-content: flex-start;
					column-gap: 24px;
				}

				/* a grid track is free to grow past its minmax() floor to fit what is in it, which would
				   push this box wider than the row left it and under the checks; nothing in a filter
				   needs to be wider than its column */
				#page-query-report .page-form.at-filter-split > .at-filter-fields > .frappe-control {
					min-width: 0;
				}

				/* two columns of equal width, so every toggle in the right-hand one starts at the same
				   place. Left to size themselves, the checks on a wrapping row each begin where the one
				   before it ended, and a row whose first label is short pushes its second toggle left of
				   the one above — tidy rows, ragged columns. Stacked closely too, as a list, rather than
				   one form row each; the controls sit a level deeper when the report groups them, so
				   this reaches both. */
				#page-query-report .page-form.at-filter-split > .at-filter-checks .frappe-control {
					margin: 0;
					flex: none;
					width: calc(50% - 12px);
					max-width: calc(50% - 12px);
				}
				#page-query-report .page-form.at-filter-split > .at-filter-checks .checkbox {
					margin: 0 0 6px;
				}

				/* collapsed filters (e.g. General Ledger) hide their check boxes: no empty box then.
				   Repeated from the bundle because the display rules above would otherwise outrank it,
				   being later in the document at the same specificity. */
				#page-query-report .page-form.at-filter-split > .at-filter-checks:not(:has(> :not(.hidden, .hide-control))) {
					display: none;
				}
			}
		`;
		document.head.appendChild(style);
	}

	const setup_filters = QueryReport.prototype.setup_filters;
	QueryReport.prototype.setup_filters = function () {
		// Frappe opens collapsed filters (e.g. General Ledger) with this.check_filter_area.css(...), which throws
		// for a report without a separate check box area: an empty one stands in, dropped before the next set up
		// (a real area is only made when the report asks for one)
		if (this._at_check_area_placeholder) {
			this.check_filter_area = undefined;
			this._at_check_area_placeholder = false;
		}
		// (another report opened: the last one's figures do not stay above it when it has none of its own)
		this.$summary?.empty().hide();
		const result = setup_filters.apply(this, arguments);
		if (!this.check_filter_area) {
			this.check_filter_area = $();
			this._at_check_area_placeholder = true;
		}

		inject_style();

		const $form = this.page.page_form;
		const $checks = $form.children('.frappe-control[data-fieldtype="Check"], .check-filter-area');
		if ($checks.length) {
			const $fields = $('<div class="at-filter-fields"></div>').append($form.children().not($checks));
			const $right = $('<div class="at-filter-checks"></div>').append($checks);
			$form.addClass("at-filter-split").append($fields, $right);
		} else {
			$form.removeClass("at-filter-split");
		}
		return result;
	};
})();
