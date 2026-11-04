# Copyright (c) 2026, Imogi and contributors
"""Keep a child table out of an export that selected nothing from it.

Frappe's exporter decides which child tables to walk from the keys of `export_fields`, and the
export dialog sends a key for **every** child table -- an empty list when nothing in it is ticked:

	{"Item": ["item_code", "item_group", "stock_uom"], "uoms": [], "taxes": [], ...}

`Exporter.get_all_exportable_fields()` stores that empty list under the key anyway, so
`get_data_to_export()` still treats the table as exported and calls `add_data_row()` once per child
row. That function grows the row list before it checks whether the table contributes any column, so
each child row becomes an extra line -- blank, because no column of that table was selected.

On an Item with 59 UOM Conversion rows, a three-column export comes back as one filled line
followed by 58 empty ones. Nothing is lost, but the file is unusable as a sheet and worthless as an
import template.

The fix is to drop a child key that selected no field: a table nobody picked a column from has no
business in the export at all. Done here rather than in the dialog so it holds for every caller --
our Export dialog, Frappe's own, and any script that calls the endpoint.
"""

from __future__ import annotations

from typing import Any

import frappe
from frappe.core.doctype.data_import.data_import import download_template as _download_template


@frappe.whitelist()
def download_template(
	doctype: str,
	export_fields: str | dict[str, list[str]] | None = None,
	export_records: str | None = None,
	export_filters: str | dict[str, Any] | list[list[Any]] | None = None,
	file_type: str = "CSV",
):
	"""Frappe's download_template, with empty child-table selections removed first."""
	fields = frappe.parse_json(export_fields)

	if isinstance(fields, dict):
		table_fieldnames = {df.fieldname for df in frappe.get_meta(doctype).get_table_fields()}
		kept = {}
		for key, fieldnames in fields.items():
			# only a child-table key is dropped, and only when it is empty: "Mandatory" and "All"
			# arrive as plain strings, and the parent's own key must always survive
			if key in table_fieldnames and isinstance(fieldnames, list) and not fieldnames:
				continue
			kept[key] = fieldnames
		fields = kept

	return _download_template(
		doctype=doctype,
		export_fields=fields,
		export_records=export_records,
		export_filters=export_filters,
		file_type=file_type,
	)
