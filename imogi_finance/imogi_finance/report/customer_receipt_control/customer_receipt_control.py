# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""Customer Receipt Control: the kuitansi tagihan issued and what is still to be paid on them — open ones by
default, the most overdue first (past their Pay By date; without one, past their date) — by branch and customer.
What is paid is their total less their outstanding (in all, the Collected card): one screen wide at 1280. A receipt's
invoices / orders and payments on hover (its number); found by its number, an invoice or order it bills, or the
customer's own reference."""

import frappe
from frappe import _
from frappe.utils import date_diff, flt, fmt_money, formatdate, today


def execute(filters=None):
	filters = frappe._dict(filters or {})
	conditions = {"docstatus": 1, "company": filters.company}
	if filters.status == "Open":
		conditions["status"] = ["in", ["Issued", "Partially Paid"]]
	elif filters.status:
		conditions["status"] = filters.status
	for field in ("branch", "customer"):
		if filters.get(field):
			conditions[field] = filters.get(field)
	if filters.from_date and filters.to_date:
		conditions["posting_date"] = ["between", [filters.from_date, filters.to_date]]
	if filters.receipt:
		conditions["name"] = filters.receipt
	if filters.customer_ref:
		conditions["customer_ref"] = ["like", f"%{filters.customer_ref}%"]
	# (the receipts billing an invoice / order)
	for field, doctype in (("sales_invoice", "Sales Invoice"), ("sales_order", "Sales Order")):
		if filters.get(field):
			billing = frappe.get_all("Customer Receipt Item", {"reference_doctype": doctype, "reference_name": filters.get(field)}, pluck="parent")
			conditions["name"] = ["in", billing or [""]] if not filters.receipt else conditions["name"]
	rows = frappe.get_all(
		"Customer Receipt", conditions,
		["name", "posting_date", "due_date", "customer", "customer_name", "customer_ref", "branch", "status", "total_amount", "paid_amount", "outstanding_amount", "stamp_type"],
	)
	add_details(rows)
	for row in rows:
		open_ = row.status in ("Issued", "Partially Paid")
		row.overdue = max(date_diff(today(), row.due_date or row.posting_date), 0) if open_ else 0
	rows.sort(key=lambda row: (-row.overdue, row.posting_date))
	return columns(), rows, None, None, summary(rows)


def add_details(rows):
	"""Each receipt's invoices / orders and payments, for its hover: "ACC-SINV-2026-00003 (166.500.000)",
	"ACC-PAY-2026-00027 22-10-2026 (50.000.000)"."""
	names = [row.name for row in rows]
	if not names:
		return
	items, payments = {}, {}
	for item in frappe.get_all("Customer Receipt Item", {"parent": ["in", names]}, ["parent", "reference_name", "amount"], order_by="idx"):
		items.setdefault(item.parent, []).append(f"{item.reference_name} ({fmt_money(item.amount, precision=0)})")
	for pay in frappe.get_all("Customer Receipt Payment", {"parent": ["in", names]}, ["parent", "payment_entry", "posting_date", "amount"], order_by="idx"):
		payments.setdefault(pay.parent, []).append(f"{pay.payment_entry} {formatdate(pay.posting_date)} ({fmt_money(pay.amount, precision=0)})")
	for row in rows:
		row.billed = items.get(row.name, [])
		row.payments = payments.get(row.name, [])


def columns():
	return [
		{"label": _("Receipt"), "fieldname": "name", "fieldtype": "Link", "options": "Customer Receipt", "width": 140},
		{"label": _("Date"), "fieldname": "posting_date", "fieldtype": "Date", "width": 100},
		{"label": _("Customer"), "fieldname": "customer_name", "fieldtype": "Data", "width": 180},
		{"label": _("Branch"), "fieldname": "branch", "fieldtype": "Link", "options": "Branch", "width": 150},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 110},
		{"label": _("Total"), "fieldname": "total_amount", "fieldtype": "Currency", "width": 130},
		{"label": _("Outstanding"), "fieldname": "outstanding_amount", "fieldtype": "Currency", "width": 130},
		{"label": _("Pay By"), "fieldname": "due_date", "fieldtype": "Date", "width": 100},
		{"label": _("Overdue"), "fieldname": "overdue", "fieldtype": "Int", "width": 80},
	]


def summary(rows):
	open_rows = [row for row in rows if row.status in ("Issued", "Partially Paid")]
	late = [row for row in open_rows if row.overdue > 0]
	return [
		{"value": len(open_rows), "label": _("Open"), "datatype": "Int", "indicator": "Blue"},
		{"value": sum(flt(row.outstanding_amount) for row in open_rows), "label": _("Outstanding"), "datatype": "Currency"},
		{"value": len(late), "label": _("Overdue"), "datatype": "Int", "indicator": "Red" if late else "Green"},
		{"value": sum(flt(row.paid_amount) for row in rows), "label": _("Collected"), "datatype": "Currency", "indicator": "Green"},
	]
