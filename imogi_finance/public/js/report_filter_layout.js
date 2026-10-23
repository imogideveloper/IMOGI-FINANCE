// Query reports: the filter fields on the left, the check boxes stacked in a column on the right, instead of
// all in one wrapping row with the checks among the fields. The filters are moved into two boxes once Frappe
// has made them (styled in imogi_finance.bundle.css); setup_filters empties the form first, boxes included.
(() => {
	const QueryReport = frappe.views.QueryReport;
	if (!QueryReport || QueryReport.prototype._imf_filter_layout) return;
	QueryReport.prototype._imf_filter_layout = true;

	const setup_filters = QueryReport.prototype.setup_filters;
	QueryReport.prototype.setup_filters = function () {
		// Frappe opens collapsed filters (e.g. General Ledger) with this.check_filter_area.css(...), which throws
		// for a report without a separate check box area: an empty one stands in, dropped before the next set up
		// (a real area is only made when the report asks for one)
		if (this._at_check_area_placeholder) {
			this.check_filter_area = undefined;
			this._at_check_area_placeholder = false;
		}
		const result = setup_filters.apply(this, arguments);
		if (!this.check_filter_area) {
			this.check_filter_area = $();
			this._at_check_area_placeholder = true;
		}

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
