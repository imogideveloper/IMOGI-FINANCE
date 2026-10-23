# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""E-materai Register: the receipts with an e-materai — recorded (its serial number, date and the journal booking its
cost) or still to record — and the e-materai cost booked in the period."""

import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
	filters = frappe._dict(filters or {})
	conditions = {"docstatus": 1, "company": filters.company, "stamp_type": "E-materai"}
	if filters.branch:
		conditions["branch"] = filters.branch
	if filters.status == "Recorded":
		conditions["stamp_journal_entry"] = ["is", "set"]
	elif filters.status == "To Record":
		conditions["stamp_journal_entry"] = ["is", "not set"]
	if filters.from_date and filters.to_date:
		conditions["posting_date"] = ["between", [filters.from_date, filters.to_date]]
	rows = frappe.get_all(
		"Customer Receipt", conditions,
		["name", "posting_date", "customer_name", "branch", "total_amount", "stamp_serial", "stamp_date", "stamp_journal_entry"],
		order_by="posting_date desc",
	)
	costs = dict(
		frappe.get_all("Journal Entry", {"name": ["in", [row.stamp_journal_entry for row in rows if row.stamp_journal_entry]], "docstatus": 1},
			["name", "total_debit"], as_list=True)
	) if any(row.stamp_journal_entry for row in rows) else {}
	for row in rows:
		row.cost = flt(costs.get(row.stamp_journal_entry))
		row.state = "Recorded" if row.stamp_journal_entry else "To Record"
	return columns(), rows, None, None, summary(rows)


def columns():
	return [
		{"label": _("Receipt"), "fieldname": "name", "fieldtype": "Link", "options": "Customer Receipt", "width": 140},
		{"label": _("Customer"), "fieldname": "customer_name", "fieldtype": "Data", "width": 180},
		{"label": _("Branch"), "fieldname": "branch", "fieldtype": "Link", "options": "Branch", "width": 150},
		{"label": _("Receipt Amount"), "fieldname": "total_amount", "fieldtype": "Currency", "width": 130},
		{"label": _("E-materai"), "fieldname": "state", "fieldtype": "Data", "width": 100},
		{"label": _("Serial No."), "fieldname": "stamp_serial", "fieldtype": "Data", "width": 160},
		{"label": _("Stamped On"), "fieldname": "stamp_date", "fieldtype": "Date", "width": 100},
		{"label": _("Journal"), "fieldname": "stamp_journal_entry", "fieldtype": "Link", "options": "Journal Entry", "width": 140},
		{"label": _("Cost"), "fieldname": "cost", "fieldtype": "Currency", "width": 100},
	]


def summary(rows):
	recorded = [row for row in rows if row.stamp_journal_entry]
	return [
		{"value": len(recorded), "label": _("Recorded"), "datatype": "Int", "indicator": "Green"},
		{"value": len(rows) - len(recorded), "label": _("To Record"), "datatype": "Int", "indicator": "Orange" if len(rows) > len(recorded) else "Green"},
		{"value": sum(row.cost for row in recorded), "label": _("Cost Booked"), "datatype": "Currency"},
	]
