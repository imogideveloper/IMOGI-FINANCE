// Copyright (c) 2026, Imogi and contributors
//
// Downloads in the desk hand out a spreadsheet, not CSV.
//
// Frappe has one CSV writer, `frappe.tools.downloadify`, and three buttons reach it: a child table's
// Download (the one on Stock Reconciliation and every other bulk-edit table), a dashboard chart's
// Export, and our own Transfer Application. The writer is replaced here rather than its callers
// patched one by one -- that way anything added later is a spreadsheet too, and there is one place to
// read when someone asks why.
//
// The rows go to the server because a browser cannot write a workbook; `excel_download.py` turns them
// into one. The Upload button beside Download is taught to read an .xlsx back, since a file its own
// table will not take would be worse than the CSV it replaced.

frappe.provide("imogi_finance.excel");

(() => {
	// ---- what the Download button writes ----
	//
	// The roles check is Frappe's own, kept word for word: this changes the format of the file, not
	// who may ask for one.
	frappe.tools.downloadify = function (data, roles, title) {
		if (roles && roles.length && !has_common(roles, roles)) {
			frappe.msgprint(
				__("Export not allowed. You need {0} role to export.", [frappe.utils.comma_or(roles)])
			);
			return;
		}
		open_url_post(frappe.request.url, {
			cmd: "imogi_finance.excel_download.rows_as_xlsx",
			title: title || __("Export"),
			data: JSON.stringify(data || []),
		});
	};

	// ---- what the Upload button beside it reads ----
	const Grid = frappe.ui.form.Grid;
	if (!Grid || Grid.prototype._imf_excel_upload) return;
	Grid.prototype._imf_excel_upload = true;

	// Frappe wires Download and Upload together inside `setup_allow_bulk_edit`, so it runs first and
	// keeps all of its work; only the upload's click handler is swapped.
	const setup_allow_bulk_edit = Grid.prototype.setup_allow_bulk_edit;
	Grid.prototype.setup_allow_bulk_edit = function () {
		const result = setup_allow_bulk_edit.call(this);
		imogi_finance.excel.rebind_upload(this);
		return result;
	};
})();

imogi_finance.excel.rebind_upload = function (grid) {
	const $upload = $(grid.wrapper).find(".grid-upload");
	if (!$upload.length) return;

	$upload.off("click").on("click", () => {
		new frappe.ui.FileUploader({
			as_dataurl: true,
			allow_multiple: false,
			// CSV still accepted: a file saved before today, or one a supplier sends, still works
			restrictions: { allowed_file_types: [".xlsx", ".csv"] },
			on_success(file) {
				const name = (file.file_name || file.file_url || "").toLowerCase();
				const rows = name.endsWith(".xlsx")
					? frappe.xcall("imogi_finance.excel_download.xlsx_as_rows", {
							content: file.dataurl,
					  })
					: Promise.resolve(
							frappe.utils.csv_to_array(frappe.utils.get_decoded_string(file.dataurl))
					  );
				rows.then((data) => imogi_finance.excel.fill_table(grid, data));
			},
		});
		return false;
	});
};

// How a cell becomes a field value. Frappe's own map, plus a date that may now arrive as a real date:
// a workbook has a date type where CSV only ever had text, so a cell Excel itself formatted comes back
// as "2026-11-11 00:00:00" and must not be pushed through the user-format reader.
const IMF_CELL = {
	Date: (value) => {
		if (!value) return value;
		const text = String(value);
		return /^\d{4}-\d{2}-\d{2}/.test(text) ? text.slice(0, 10) : frappe.datetime.user_to_str(text);
	},
	Int: (value) => cint(value),
	Check: (value) => cint(value),
	Float: (value) => flt(value),
	Currency: (value) => flt(value),
};

// The template's shape is Frappe's and is not ours to change: row 3 (index 2) holds the fieldnames and
// the rows from the eighth (index 7) hold the data, whichever of the two formats it was read from.
imogi_finance.excel.fill_table = function (grid, data) {
	data = data || [];
	if (cint(data.length) - 7 > 5000) {
		frappe.throw(__("Cannot import table with more than 5000 rows."));
	}

	const fieldnames = data[2] || [];
	grid.frm.clear_table(grid.df.fieldname);

	data.slice(7).forEach((row) => {
		const filled = (row || []).some((cell) => cell !== "" && cell !== null && cell !== undefined);
		if (!filled) return;

		const child = grid.frm.add_child(grid.df.fieldname);
		(row || []).forEach((value, index) => {
			const fieldname = fieldnames[index];
			const df = fieldname && frappe.meta.get_docfield(grid.df.options, fieldname);
			if (!df) return;
			child[fieldname] = IMF_CELL[df.fieldtype] ? IMF_CELL[df.fieldtype](value) : value;
		});
	});

	grid.frm.refresh_field(grid.df.fieldname);
	frappe.msgprint({ message: __("Table updated"), title: __("Success"), indicator: "green" });
};
