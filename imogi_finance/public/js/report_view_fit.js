// Report View (/app/<doctype>/view/report): each column as wide as its header and its widest value (measured
// in the table's font), so nothing is cut; the room left on the page shared out to the text columns, so the
// table spans the page. Widths saved with a report, or set by dragging a column, are kept.
(() => {
	const ReportView = frappe.views.ReportView;
	if (!ReportView || ReportView.prototype._imf_fit) return;
	ReportView.prototype._imf_fit = true;

	const MIN_WIDTH = 70;
	const MAX_WIDTH = 480; // a long text (a description ...) stays cut beyond this
	const MAX_EXTRA = 160; // room shared out to a column at most, else the table ends short of the page
	const CELL_PADDING = 20; // the cell's padding and border, and tabular digits (wider than measured)
	const HEADER_PADDING = 30; // and the header's dropdown button
	const FIXED_COLUMNS = 33 + 45 + 4; // the checkbox and row number columns, the borders

	// the columns are set up before the table is drawn, or redrawn with new data / columns
	const setup_columns = ReportView.prototype.setup_columns;
	ReportView.prototype.setup_columns = function () {
		const result = setup_columns.apply(this, arguments);
		try {
			if (this.data?.length && this.$datatable_wrapper) fit_columns(this, this.data);
		} catch (e) {
			console.error(e); // a measure gone wrong leaves Frappe's widths
		}
		return result;
	};

	// a link shown by its title (Customer: its name): titles come after the table is drawn, the column
	// widened then if one is wider
	const set_link_title_field_value = ReportView.prototype.set_link_title_field_value;
	ReportView.prototype.set_link_title_field_value = function () {
		const result = set_link_title_field_value.apply(this, arguments);
		const fields = this.link_title_doctype_fields || {};
		Promise.all(Object.keys(fields).map((name) => this.get_link_title_field_value(fields[name], name)))
			.then(() => widen_for_titles(this))
			.catch((e) => console.error(e));
		return result;
	};

	function widen_for_titles(view) {
		const datatable = view.datatable;
		const fitted = view._at_fitted || {};
		if (!datatable || !view.data?.length) return;
		const measure = text_measurer(view.$datatable_wrapper[0]);
		let changed = false;
		for (const column of datatable.getColumns()) {
			const df = column.docfield;
			// only ours, not one saved or dragged
			if (df?.fieldtype !== "Link" || !fitted[column.id] || cint(column.width) !== fitted[column.id]) continue;
			let width = cint(column.width);
			for (const row of view.data) {
				const text = cell_text(view, row, column, df);
				if (text) width = Math.max(width, Math.min(MAX_WIDTH, measure(text) + CELL_PADDING));
			}
			if (width > cint(column.width)) {
				datatable.datamanager.updateColumn(column.colIndex, { width });
				datatable.columnmanager.setColumnHeaderWidth(column.colIndex);
				datatable.columnmanager.setColumnWidth(column.colIndex);
				fitted[column.id] = width;
				changed = true;
			}
		}
		if (changed) datatable.style.setBodyStyle();
	}

	function fit_columns(view, values) {
		const saved = view.report_doc?.json?.column_widths || {};
		const fitted = (view._at_fitted ??= {});
		const measure = text_measurer(view.$datatable_wrapper[0]);
		const sized = [];

		for (const column of view.columns) {
			// saved with the report, or dragged since we set it: theirs
			if (saved[column.id] || (fitted[column.id] && cint(column.width) !== fitted[column.id])) continue;
			const df = column.docfield || {};
			let width = measure(column.name || "", true) + HEADER_PADDING;
			if (df.fieldtype !== "Check") {
				for (const row of values) {
					const text = cell_text(view, row, column, df);
					if (text) width = Math.max(width, measure(text) + CELL_PADDING);
				}
			}
			column.width = Math.round(Math.min(MAX_WIDTH, Math.max(MIN_WIDTH, width)));
			sized.push(column);
		}

		// the room left on the page, shared out to the text columns
		const room = view.$datatable_wrapper.width() - FIXED_COLUMNS - view.columns.reduce((sum, c) => sum + cint(c.width), 0);
		const growing = sized.filter((c) => !["Check", "Int", "Float", "Currency", "Percent"].includes(c.docfield?.fieldtype));
		if (room > 0 && growing.length) {
			const extra = Math.min(MAX_EXTRA, Math.floor(room / growing.length));
			growing.forEach((c) => (c.width += extra));
		}
		sized.forEach((c) => (fitted[c.id] = c.width));
	}

	// the text a cell shows: the value formatted as the field's type (a date, an amount, a link's title)
	function cell_text(view, row, column, df) {
		// a status from the docstatus: the indicator's label
		if (column.field === "docstatus") return frappe.get_indicator(row, view.doctype)?.[0] || "";
		const child = df.parent && df.parent !== view.doctype;
		let value = child ? row[`${df.parent}:${column.field}`] ?? row[column.field] : row[column.field];
		if (value == null || value === "") return "";
		if (["Link", "Dynamic Link"].includes(df.fieldtype)) {
			value = frappe.utils.get_link_title(df.options, value) || value;
			return String(value);
		}
		if (["Data", "Select", "Read Only"].includes(df.fieldtype)) return String(value);
		const div = document.createElement("div");
		div.innerHTML = frappe.format(value, df, { only_value: true }, row);
		return div.textContent.trim().split("\n")[0];
	}

	// the fonts of the table's cells and headers, read off a hidden cell of each
	function text_measurer(element) {
		const probe = $(`<div class="datatable" style="position:absolute; visibility:hidden">
			<div class="dt-cell"><div class="dt-cell__content">x</div></div>
			<div class="dt-cell dt-cell--header"><div class="dt-cell__content">x</div></div>
		</div>`).appendTo(element);
		const fonts = probe
			.find(".dt-cell__content")
			.toArray()
			.map((cell) => {
				const style = getComputedStyle(cell);
				return {
					font: `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`,
					spacing: parseFloat(style.letterSpacing) || 0,
				};
			});
		probe.remove();
		const context = document.createElement("canvas").getContext("2d");
		return (text, header) => {
			const { font, spacing } = fonts[header ? 1 : 0];
			context.font = font;
			return Math.ceil(context.measureText(text).width + spacing * text.length);
		};
	}
})();
