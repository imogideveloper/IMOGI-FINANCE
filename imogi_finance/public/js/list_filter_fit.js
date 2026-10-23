// List views: each standard filter (the inputs and selects above the list) wide enough for its label and, for a
// select, its longest option: Frappe gives each a sixth of the row, at least 150px, so "Advance Payment Status"
// or "Default Source Warehouse" came out cut. Measured in the control's own font after each render; widened only.
// Query reports' filters the same, their value too ("PT. Astra Auto Trust" in a Company filter), again as it changes.
(() => {
	const ListView = frappe.views.ListView;
	if (!ListView || ListView.prototype._imf_filter_fit) return;
	ListView.prototype._imf_filter_fit = true;

	const render = ListView.prototype.render;
	ListView.prototype.render = function () {
		const out = render.apply(this, arguments);
		fit_filters(this);
		// (again when the filters show or resize: on the first render they are still hidden; and once the web font
		// is in, a label measured in the fallback one coming out narrower than it is)
		const section = this.page?.page_form?.find(".standard-filter-section").get(0);
		if (section && !section._at_fit_observer) {
			section._at_fit_observer = new ResizeObserver(frappe.utils.debounce(() => fit_filters(this), 50));
			section._at_fit_observer.observe(section);
		}
		document.fonts?.ready.then(() => fit_filters(this));
		return out;
	};

	const canvas = document.createElement("canvas").getContext("2d");

	function fit_filters(listview) {
		const section = listview.page?.page_form?.find(".standard-filter-section").get(0);
		if (!section) return;
		fit_controls(section.querySelectorAll(":scope > .frappe-control"));
	}

	// ---- query reports ----
	const QueryReport = frappe.views.QueryReport;
	if (QueryReport && !QueryReport.prototype._imf_filter_fit) {
		QueryReport.prototype._imf_filter_fit = true;
		const setup_filters = QueryReport.prototype.setup_filters;
		QueryReport.prototype.setup_filters = function () {
			const out = setup_filters.apply(this, arguments);
			const form = this.page?.page_form?.get(0);
			if (form) {
				const fit = frappe.utils.debounce(() => fit_controls(form.querySelectorAll(".frappe-control")), 50);
				fit();
				document.fonts?.ready.then(fit);
				if (!form._at_fit_observer) {
					form._at_fit_observer = new ResizeObserver(fit);
					form._at_fit_observer.observe(form);
					// (a value chosen: a link's name can be longer than the label)
					form.addEventListener("change", fit);
					form.addEventListener("awesomplete-selectcomplete", fit);
				}
			}
			return out;
		};
	}

	function fit_controls(controls) {
		for (const control of controls) {
			if (control.dataset.fieldtype === "Check" || !control.offsetParent) continue;
			const field = control.querySelector("select, input:not([type=checkbox])");
			if (!field) continue;
			const style = getComputedStyle(field);
			canvas.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
			const texts = [field.getAttribute("placeholder") || "", field.value || ""];
			if (field.tagName === "SELECT") texts.push(...[...field.options].map((option) => option.text));
			// (with the input's letter spacing: the canvas leaves it out, and it is wider by it per letter)
			const spacing = parseFloat(style.letterSpacing) || 0;
			const widest = Math.max(...texts.map((text) => canvas.measureText(String(text).trim()).width + spacing * String(text).trim().length));
			// (+ its padding and a select's arrow; an input beside a match-type button (≈) sized by itself, so widened
			// itself; the control then by the box around it)
			const field_need = Math.ceil(widest + parseFloat(style.paddingLeft) + parseFloat(style.paddingRight) + (field.tagName === "SELECT" ? 20 : 0) + 2);
			// (a floor, set whatever the width now: the input is sized by its content, its placeholder not counted; its
			// control, as wide as its input and button by imogi_finance.bundle.css, follows)
			if (field.closest(".input-group")) {
				field.style.minWidth = `${field_need}px`;
				// (a width set on an earlier pass, before Frappe added the button, taken off)
				Object.assign(control.style, { flex: "", maxWidth: "", minWidth: "" });
				continue;
			}
			const need = Math.ceil(field_need + control.getBoundingClientRect().width - field.clientWidth);
			if (need > control.getBoundingClientRect().width) {
				Object.assign(control.style, { flex: `0 0 ${need}px`, maxWidth: "none", minWidth: `${need}px` });
			}
		}
	}
})();
