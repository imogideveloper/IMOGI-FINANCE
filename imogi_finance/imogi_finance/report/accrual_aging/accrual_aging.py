# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""Accrual Aging: each accrual still outstanding on a date and for how long, from its posting or from the end of the month its
service was used. As of a past date it stays what it was then: only what was settled by that date is taken off. An old accrual
is one to ask about, not one to release for its age. In sum: how many, how much, how old, how much over 90 days."""

import frappe
from frappe import _
from frappe.utils import cint, date_diff, flt, formatdate, get_last_day, getdate, today

OLD = 90


def execute(filters=None):
	filters = frappe._dict(filters or {})
	columns = [
		{"label": _("Accrual"), "fieldname": "accrual_register", "fieldtype": "Link", "options": "Accrual Register", "width": 145},
		{"label": _("Service Name"), "fieldname": "service_name", "fieldtype": "Data", "width": 225},
		{"label": _("Branch"), "fieldname": "branch", "fieldtype": "Data", "width": 190},
		{"label": _("Reference"), "fieldname": "service_reference", "fieldtype": "Data", "width": 110},
		{"label": _("Period"), "fieldname": "month", "fieldtype": "Data", "width": 90},
		{"label": _("Posting Date"), "fieldname": "posting_date", "fieldtype": "Date", "width": 115},
		{"label": _("Outstanding"), "fieldname": "outstanding", "fieldtype": "Currency", "width": 125, "align": "right"},
		{"label": _("Age"), "fieldname": "days", "fieldtype": "Int", "width": 85, "align": "right", "disable_total": 1},
	]
	if not filters.company:
		return columns, []
	as_of = getdate(filters.as_of_date or today())
	conditions = {"company": filters.company, "docstatus": 1, "posting_date": ["<=", as_of]}
	for field in ("accrual_type", "cost_center", "branch"):
		if filters.get(field):
			conditions[field] = filters[field]
	registers = frappe.get_list(
		"Accrual Register", filters=conditions, limit_page_length=0,
		fields=["name", "accrual_type", "service_name", "service_reference", "service_period", "cost_center", "branch", "posting_date", "amount"],
	)  # fmt: skip
	settled = {}
	for row in frappe.get_all(
		"Accrual Allocation",
		{"accrual_register": ["in", [r.name for r in registers] or [""]], "status": "Active", "posting_date": ["<=", as_of]},
		["accrual_register", "allocated_amount", "allocation_type"],
	):
		if row.allocation_type == "Adjustment":
			# (the estimate itself, more or less of it)
			row.allocated_amount = -flt(row.allocated_amount)
		settled[row.accrual_register] = settled.get(row.accrual_register, 0) + flt(row.allocated_amount)
	names = dict(frappe.get_all("Accrual Type", fields=["name", "type_name"], as_list=True))
	rows = []
	for reg in registers:
		outstanding = flt(reg.amount - settled.get(reg.name, 0), 2)
		if not outstanding:
			continue
		since = get_last_day(reg.service_period) if filters.based_on == "Service Month" and reg.service_period else reg.posting_date
		days = max(date_diff(as_of, since), 0)
		if filters.older_than and days <= cint(filters.older_than):
			continue
		rows.append(
			{
				"accrual_register": reg.name, "service_name": reg.service_name or names.get(reg.accrual_type), "service_reference": reg.service_reference,
				"month": formatdate(reg.service_period, "MMM YYYY") if reg.service_period else None, "branch": reg.branch or reg.cost_center, "posting_date": reg.posting_date,
				"days": days, "outstanding": outstanding,
			}
		)  # fmt: skip
	rows.sort(key=lambda row: (-row["days"], row["accrual_register"]))
	return columns, rows, None, None, summary(rows, filters.company)


def summary(rows, company):
	currency = frappe.get_cached_value("Company", company, "default_currency")
	oldest = max((row["days"] for row in rows), default=0)
	old = sum(row["outstanding"] for row in rows if row["days"] > OLD)
	return [
		{"label": _("Open Accruals"), "value": len(rows), "datatype": "Int", "indicator": "Blue"},
		{"label": _("Outstanding"), "value": sum(row["outstanding"] for row in rows), "datatype": "Currency", "currency": currency},
		{"label": _("Oldest"), "value": _("{0} days").format(oldest), "datatype": "Data", "indicator": "Red" if oldest > OLD else "Green"},
		{"label": _("Over {0} Days").format(OLD), "value": old, "datatype": "Currency", "currency": currency, "indicator": "Red" if old else "Green"},
	]
