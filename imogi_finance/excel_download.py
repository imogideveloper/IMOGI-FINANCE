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
