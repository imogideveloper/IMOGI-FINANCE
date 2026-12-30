# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""A month's accruals from one Excel file (plan-accrual-samain-acuan.md): a template already filled with what was accrued
before, or with every branch, and back as drafts. All of the file or none of it; nothing is submitted here."""

import base64
import re
from io import BytesIO

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt, get_last_day, getdate

from imogi_finance import accrual

COLUMNS = ("Service Name", "Accrual Type", "Branch", "Cost Center", "Service Reference", "Supplier", "Service Month", "Posting Date", "Amount", "Remarks", "Reason for a Second Accrual", "Last Amount")
WIDTHS = (30, 18, 28, 20, 22, 26, 14, 14, 18, 28, 28, 18)
FIELDS = {
	"Service Name": "service_name", "Branch": "branch", "Cost Center": "cost_center", "Service Reference": "service_reference",
	"Remarks": "remarks", "Reason for a Second Accrual": "duplicate_reason",
}  # fmt: skip
PREVIOUS, BRANCHES, EMPTY = "Previous Accruals", "All Branches", "Empty"
MOST = 500


@frappe.whitelist()
def template(company: str, service_month: str, posting_date: str, start_from: str = PREVIOUS):
	"""The Excel file to fill in: one accrual a row, those without an Amount are left out when it comes back."""
	from openpyxl import Workbook
	from openpyxl.styles import Font, PatternFill
	from openpyxl.utils import get_column_letter

	frappe.has_permission("Accrual Register", "create", throw=True)
	accrual.check_enabled(company)
	month, posting = accrual.month(service_month), getdate(posting_date)
	book = Workbook()
	sheet = book.active
	sheet.title = "Accruals"
	sheet.append(COLUMNS)
	for row in rows_for(company, month, start_from):
		sheet.append([row.get("service_name"), row.get("type_name"), row.get("branch"), row.get("cost_center"), row.get("service_reference"), row.get("supplier"),
			None if row.get("no_month") else month.strftime("%m/%Y"), posting, None, None, None, row.get("amount")])  # fmt: skip
	for cell in sheet[1]:
		cell.font, cell.fill = Font(bold=True, color="12337A"), PatternFill("solid", fgColor="E3EEFF")
	for index, width in enumerate(WIDTHS, 1):
		sheet.column_dimensions[get_column_letter(index)].width = width
	for line in sheet.iter_rows(min_row=2, max_row=max(sheet.max_row, 60)):
		for name, cell in zip(COLUMNS, line, strict=True):
			# (a customer number keeps its zeros in front)
			cell.number_format = {"Amount": "#,##0", "Last Amount": "#,##0", "Posting Date": "DD-MM-YYYY"}.get(name, "@")
	sheet.freeze_panes = "B2"
	content = BytesIO()
	book.save(content)
	frappe.response.update({"filename": f"accrual-{month:%Y-%m}.xlsx", "filecontent": content.getvalue(), "type": "binary"})


def rows_for(company, month, start_from):
	kinds = frappe.get_list("Accrual Type", filters={"company": company, "enabled": 1}, fields=["name", "type_name", "default_supplier", "service_period_required"], order_by="type_name", limit_page_length=0)
	names = {kind.name: kind.type_name for kind in kinds}
	no_month = {kind.name for kind in kinds if not kind.service_period_required}
	if start_from == PREVIOUS:
		# (what this month has already is not asked for again)
		# (one without a month: posted in it, or still open)
		of, fields = {"company": company, "docstatus": ["<", 2]}, ["accrual_type", "cost_center", "service_reference"]
		unset = {**of, "service_period": ["is", "not set"]}
		done = {
			(r.accrual_type, r.cost_center, r.service_reference or "")
			for filters in ({**of, "service_period": month}, {**unset, "posting_date": ["between", [month, get_last_day(month)]]}, {**unset, "outstanding_accrual": [">", 0]})
			for r in frappe.get_all("Accrual Register", filters, fields)
		}
		return [
			{**row, "type_name": names[row.accrual_type], "no_month": row.accrual_type in no_month}
			for row in accrual.services(company)
			if row.accrual_type in names and (row.accrual_type, row.cost_center, row.service_reference or "") not in done
		]
	if start_from == BRANCHES:
		found = []
		for branch in frappe.get_list("Branch", pluck="name", order_by="name", limit_page_length=0):
			center = accrual.cost_center_of(branch)
			if center and frappe.get_cached_value("Cost Center", center, "company") == company:
				found += [
					{"service_name": f"{kind.type_name} {branch}", "type_name": kind.type_name, "branch": branch, "cost_center": center, "supplier": kind.default_supplier, "no_month": kind.name in no_month}
					for kind in kinds
				]
		return found
	return []


@frappe.whitelist(methods=["POST"])
def create_drafts(company: str, content: str):
	"""The filled file (base64) as draft registers: their names. Anything wrong with a row: all of it told, none made."""
	from openpyxl import load_workbook

	frappe.has_permission("Accrual Register", "create", throw=True)
	accrual.check_enabled(company)
	try:
		sheet = load_workbook(BytesIO(base64.b64decode(content.split(",")[-1])), data_only=True, read_only=True).worksheets[0]
		lines = [list(line) for line in sheet.iter_rows(values_only=True)]
	except Exception:
		frappe.throw(_("This is not an Excel file (.xlsx) that can be read. Use the template."), title=_("Not Read"))
	header = [cstr(value).strip() for value in (lines[0] if lines else [])]
	missing = [name for name in ("Accrual Type", "Service Month", "Posting Date", "Amount") if name not in header]
	if missing:
		frappe.throw(_("The file has no column {0}. Use the template.").format(", ".join(map(frappe.bold, missing))), title=_("Another File"))
	filled = []
	for number, line in enumerate(lines[1:], 2):
		row = dict(zip(header, line, strict=False))
		if cstr(row.get("Amount")).strip():
			filled.append((number, row))
	if not filled:
		frappe.throw(_("No row of the file has an Amount."), title=_("Nothing to Make"))
	if len(filled) > MOST:
		frappe.throw(_("At most {0} accruals at once: the file has {1}.").format(MOST, len(filled)))
	kinds = {}
	for kind in frappe.get_all("Accrual Type", {"company": company}, ["name", "type_name"]):
		kinds[kind.name.lower()] = kinds[kind.type_name.lower()] = kind.name
	made, wrong, seen = [], [], {}
	frappe.db.savepoint("accrual_upload")
	for number, row in filled:
		messages = len(frappe.local.message_log)
		try:
			doc = frappe.get_doc({"doctype": "Accrual Register", "company": company, "method": accrual.NEW, **values(row, kinds)}).insert()
			same = (doc.accrual_type, doc.cost_center, doc.service_reference, doc.service_period)
			if same in seen and not doc.duplicate_reason:
				frappe.throw(_("The same service and month as row {0}.").format(seen[same]))
			seen[same] = number
			made.append(doc.name)
		except (frappe.ValidationError, frappe.PermissionError) as error:
			del frappe.local.message_log[messages:]
			wrong.append(_("Row {0}: {1}").format(number, cstr(error) or type(error).__name__))
	if wrong:
		frappe.db.rollback(save_point="accrual_upload")
		more = _("...and {0} more.").format(len(wrong) - 20) if len(wrong) > 20 else ""
		frappe.throw("<br>".join([*wrong[:20], *filter(None, [more])]), title=_("Nothing Was Made: Correct the File"))
	return made


def values(row, kinds):
	kind = cstr(row.get("Accrual Type")).strip()
	if kind.lower() not in kinds:
		frappe.throw(_("Accrual Type {0} is not known.").format(frappe.bold(kind or "-")))
	amount = row.get("Amount")
	if not isinstance(amount, int | float):
		amount = rupiah(cstr(amount))
	found = {field: text(row.get(name)) for name, field in FIELDS.items()}
	for name, doctype in (("branch", "Branch"), ("cost_center", "Cost Center")):
		if found[name] and not frappe.db.exists(doctype, found[name]):
			frappe.throw(_("{0} {1} is not known.").format(_(doctype), frappe.bold(found[name])))
	supplier = text(row.get("Supplier"))
	if supplier:
		found["supplier"] = frappe.db.exists("Supplier", supplier) or frappe.db.get_value("Supplier", {"supplier_name": supplier})
		if not found["supplier"]:
			frappe.throw(_("{0} {1} is not known.").format(_("Supplier"), frappe.bold(supplier)))
	if not found["branch"] and not found["cost_center"]:
		frappe.throw(_("Give its Branch or Cost Center."))
	month = row.get("Service Month")
	# (left empty: the register says whether its type needs it)
	return {**found, "accrual_type": kinds[kind.lower()], "amount": flt(amount), "service_period": day(month) if cstr(month).strip() else None, "posting_date": day(row.get("Posting Date"))}


def text(value):
	# (a customer number Excel took for a number)
	return cstr(cint(value) if isinstance(value, float) and value.is_integer() else value).strip()


def rupiah(value):
	"""An amount typed as text: "Rp 1.250.000", "1.250.000,50"."""
	digits = re.sub(r"[^\d,.\-]", "", value)
	if not re.fullmatch(r"-?\d{1,3}(\.\d{3})*(,\d+)?|-?\d+(,\d+)?", digits):
		frappe.throw(_("Amount {0} is not a number.").format(frappe.bold(value)))
	return flt(digits.replace(".", "").replace(",", "."))


def day(value):
	"""A date of the file: Excel's own, "12/2026" or "31-12-2026"."""
	if hasattr(value, "year"):
		return getdate(value)
	parts = re.split(r"[-/.]", cstr(value).strip())
	try:
		if len(parts) == 2:
			parts = ["1", *parts]
		if len(parts) == 3 and all(parts):
			year_first = len(parts[0]) == 4
			return getdate("-".join(parts if year_first else reversed(parts)))
	except Exception:
		pass
	frappe.throw(_("{0} is not a date (31-12-2026, or 12/2026 for a month).").format(frappe.bold(cstr(value) or "-")))
