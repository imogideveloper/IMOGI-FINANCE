# Copyright (c) 2026, Imogi Indonesia and contributors
"""Every download in the desk written as a real spreadsheet.

The desk has two kinds of export. Reports and Data Import build an .xlsx on the server and already
offer it first. The other kind is `frappe.tools.downloadify`, which stitches rows into CSV in the
browser -- a child table's Download button, a dashboard chart's Export, our own Transfer Application --
and it has no choice to offer: the browser cannot write a workbook on its own.

CSV is not a spreadsheet, it is a text file Excel guesses at. Opened on a machine whose list separator
is ";" the whole row lands in one column; an account number loses its leading zeros to a number cast;
a date becomes whatever the reader assumes. So the rows are posted here instead and come back as a
workbook, and `xlsx_as_rows` reads one back -- a Download whose own Upload cannot take the file would
be a worse answer than CSV.
"""

import base64
import json
from contextlib import contextmanager

import frappe
from frappe import _


@frappe.whitelist()
def rows_as_xlsx():
	"""The rows posted by `frappe.tools.downloadify`, returned as one .xlsx.

	Posted as a form rather than fetched, because the answer is a file: the browser saves it the way it
	saves a report export, which is the same path through `provide_binary_file`.
	"""
	from frappe.utils.xlsxutils import build_xlsx_response

	title = frappe.form_dict.get("title") or _("Export")
	try:
		rows = json.loads(frappe.form_dict.get("data") or "[]")
	except ValueError:
		frappe.throw(_("The rows to export could not be read."))
	if not isinstance(rows, list):
		frappe.throw(_("The rows to export could not be read."))

	build_xlsx_response(_sheet(rows), title)


@frappe.whitelist()
def xlsx_as_rows(content: str) -> list:
	"""An uploaded workbook as rows, so a table's Upload can take what its Download gave.

	`content` is the data URL the file uploader produces ("data:<type>;base64,<payload>").
	"""
	from frappe.utils.xlsxutils import read_xlsx_file_from_attached_file

	payload = (content or "").split(",", 1)[-1]
	try:
		raw = base64.b64decode(payload)
	except Exception:
		frappe.throw(_("The uploaded file could not be read."))
	return _sheet(read_xlsx_file_from_attached_file(fcontent=raw) or [])


def _sheet(rows) -> list[list]:
	"""Rows a sheet can hold: an empty cell is "", never None -- the bulk-edit template leaves a cell
	empty wherever a field has no value, and both the writer and the reader hand those back as None."""
	return [["" if cell is None else cell for cell in (row or [])] for row in rows]
@contextmanager
def workbook_instead_of_csv(*modules):
	"""Make `build_csv_response` write a workbook, for the length of one call and no longer.

	Scoped on purpose. The CSV writer is still there and still right for anyone who picks CSV in an
	export dialog; what is replaced is only the answer given by a button that offers no choice.

	Two places have to be swapped because Python binds the name at import: the module everyone
	imports from, and -- where a caller did `from ... import build_csv_response` at the top of its
	own file -- that caller's own namespace, which already holds the original function object.
	"""
	from frappe.utils import csvutils

	original = csvutils.build_csv_response
	targets = [(csvutils, "build_csv_response")]
	targets += [
		(module, "build_csv_response")
		for module in modules
		if getattr(module, "build_csv_response", None) is original
	]
	for module, name in targets:
		setattr(module, name, _xlsx_response)
	try:
		yield
	finally:
		for module, name in targets:
			setattr(module, name, original)


def _xlsx_response(data, filename):
	"""`build_csv_response`'s shape, answering with a workbook instead."""
	from frappe.utils.xlsxutils import build_xlsx_response

	build_xlsx_response(_sheet(data or []), filename)


@frappe.whitelist()
def download_errored_template(data_import_name: str):
	"""Data Import > Export Errored Rows, as a workbook.

	The file exists to be corrected and imported again, and Data Import already accepts .xlsx, so
	nothing downstream has to learn anything new.
	"""
	from frappe.core.doctype.data_import import importer
	from frappe.core.doctype.data_import.data_import import download_errored_template as original

	with workbook_instead_of_csv(importer):
		return original(data_import_name)


@frappe.whitelist()
def download_import_log(data_import_name: str):
	"""Data Import > Export Import Log, as a workbook."""
	from frappe.core.doctype.data_import import importer
	from frappe.core.doctype.data_import.data_import import download_import_log as original

	with workbook_instead_of_csv(importer):
		return original(data_import_name)


@frappe.whitelist()
def download_raw_materials(doc, warehouses=None):
	"""Production Plan > Download Materials Request Plan, as a workbook.

	This one imports build_csv_response at the top of its own module, so that namespace is swapped
	too -- patching only frappe.utils.csvutils would leave it holding the original.
	"""
	from erpnext.manufacturing.doctype.production_plan import production_plan
	from erpnext.manufacturing.doctype.production_plan.production_plan import (
		download_raw_materials as original,
	)

	with workbook_instead_of_csv(production_plan):
		return original(doc, warehouses)
