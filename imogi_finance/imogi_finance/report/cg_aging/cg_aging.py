# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""CG Aging: the money received whose owner is still not found on a date, the oldest first, and for how long since it came in. As of a
past date it stays what it was then: only what was cleared by that date is taken off. Late: over the days of CG Settings."""

import frappe
from frappe import _
from frappe.utils import cint, date_diff, flt, fmt_money, getdate, today

from imogi_finance import customer_guarantee as cg


def execute(filters=None):
	filters = frappe._dict(filters or {})
	columns = [
		{"label": _("CG"), "fieldname": "name", "fieldtype": "Link", "options": "CG Register", "width": 125},
		{"label": _("Sender Name"), "fieldname": "sender_name", "fieldtype": "Data", "width": 185, "align": "left"},
		{"label": _("Received In"), "fieldname": "bank_ledger", "fieldtype": "Link", "options": "Account", "width": 160},
		{"label": _("Received On"), "fieldname": "transaction_date", "fieldtype": "Date", "width": 118},
		{"label": _("Received"), "fieldname": "original_amount", "fieldtype": "Currency", "width": 110, "align": "right"},
		{"label": _("Cleared"), "fieldname": "cleared", "fieldtype": "Currency", "width": 105, "align": "right"},
		{"label": _("Outstanding"), "fieldname": "outstanding", "fieldtype": "Currency", "width": 115, "align": "right"},
		{"label": _("Age"), "fieldname": "days", "fieldtype": "Int", "width": 80, "align": "right", "disable_total": 1},
	]
	if not filters.company:
		return columns, []
	limit = cint(cg.settings(filters.company).aging_alert_days)
	over = limit if filters.older_than == "limit" else cint(filters.older_than)
	rows = []
	for row in outstanding_on(filters.company, getdate(filters.as_of_date or today()), {"bank_ledger": filters.received_in} if filters.received_in else None):
		row.late = cint(bool(limit and row.days > limit))
		if row.outstanding and not (filters.older_than and row.days <= over):
			rows.append(row)
	rows.sort(key=lambda row: (-row.days, row.name))
	return columns, rows, None, None, summary(rows, filters.company, limit)


def outstanding_on(company, as_of, conditions=None):
	"""Each register booked by a date, with what was cleared of it by then. (Reversed, one is on the books until that day.)"""
	registers = frappe.get_list(
		"CG Register",
		filters={"company": company, "docstatus": 1, "posting_date": ["<=", as_of], **(conditions or {})},
		fields=["name", "sender_name", "bank_ledger", "bank_description", "branch", "transaction_date", "original_amount", "cg_account", "journal_entry", "reversal_date", "reversal_journal"],
		limit_page_length=0,
	)
	cleared = {}
	for row in clearings_on([row.name for row in registers], as_of):
		if not row.back:
			cleared[row.cg_register] = cleared.get(row.cg_register, 0) + flt(row.clearing_amount)
	for row in registers:
		row.cleared = flt(cleared.get(row.name), 2)
		row.back = bool(row.reversal_date and getdate(row.reversal_date) <= as_of)
		row.outstanding = 0 if row.back else flt(row.original_amount - row.cleared, 2)
		row.days = max(date_diff(as_of, row.transaction_date), 0)
	return registers


def clearings_on(registers, as_of):
	"""The clearings of these posted by a date; `back`: reversed by then too."""
	rows = frappe.get_all(
		"CG Clearing",
		{"cg_register": ["in", registers or [""]], "docstatus": 1, "status": ["in", ["Posted", "Reversed"]], "posting_date": ["<=", as_of]},
		["cg_register", "clearing_amount", "payment_entry", "journal_entry", "reversal_date", "reversal_journal"],
	)
	for row in rows:
		row.back = bool(row.reversal_date and getdate(row.reversal_date) <= as_of)
	return rows


def summary(rows, company, limit):
	currency = frappe.get_cached_value("Company", company, "default_currency")
	money = lambda amount: fmt_money(amount, 0, currency)
	late = sum(row.outstanding for row in rows if row.late)
	oldest = max((row.days for row in rows), default=0)
	cards = [
		{"label": _("Open CG"), "value": len(rows), "datatype": "Int", "indicator": "Blue"},
		{"label": _("Outstanding"), "value": money(sum(row.outstanding for row in rows)), "datatype": "Data"},
		{"label": _("Oldest"), "value": _("1 day") if oldest == 1 else _("{0} days").format(oldest), "datatype": "Data", "indicator": "Red" if limit and oldest > limit else "Green"},
	]
	if limit:
		cards.append({"label": _("Over {0} Days").format(limit), "value": money(late), "datatype": "Data", "indicator": "Red" if late else "Green"})
	return cards
