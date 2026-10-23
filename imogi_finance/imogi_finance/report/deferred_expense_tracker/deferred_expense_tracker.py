# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""Deferred Expense Tracker: each deferred line of a Purchase Invoice or a Payment Voucher (an expense paid in
advance), its period, how many of its months are expensed by the date and what is left in its prepaid account
(deferred_expense.py)."""

import frappe
from frappe import _
from frappe.utils import add_months, cint, flt, fmt_money, get_last_day, getdate, today

from imogi_finance.deferred_expense import get_booked, tracker_rows


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.company:
		return [], []
	as_of = getdate(filters.as_of_date or today())
	rows = tracker_rows(filters.company, as_of, filters.prepaid_account)
	currency = frappe.get_cached_value("Company", filters.company, "default_currency")
	money = lambda value: fmt_money(value, precision=0, currency=currency)
	if filters.per_month:
		return per_month(filters, rows, as_of, money)
	if filters.status:
		rows = [row for row in rows if row["status"] == filters.status]
	columns = [
		{"label": _("Voucher Type"), "fieldname": "voucher_type", "fieldtype": "Data", "hidden": 1},
		{"label": _("Document"), "fieldname": "invoice", "fieldtype": "Dynamic Link", "options": "voucher_type", "width": 150},
		{"label": _("Expense"), "fieldname": "expense_account", "fieldtype": "Link", "options": "Account", "width": 220},
		{"label": _("Period"), "fieldname": "period", "fieldtype": "Data", "width": 130},
		{"label": _("Months"), "fieldname": "months_done", "fieldtype": "Int", "width": 90},
		{"label": _("Prepaid"), "fieldname": "total", "fieldtype": "Currency", "width": 120},
		{"label": _("Expensed"), "fieldname": "expensed", "fieldtype": "Currency", "width": 120},
		{"label": _("Remaining"), "fieldname": "remaining", "fieldtype": "Currency", "width": 120},
	]
	for row in rows:
		row["period"] = f"{getdate(row['service_start_date']).strftime('%m/%y')} – {getdate(row['service_end_date']).strftime('%m/%y')}"
	running = sum(1 for row in rows if row["status"] == "Running")
	cards = [
		{"value": money(sum(row["total"] for row in rows)), "label": _("Prepaid"), "datatype": "Data", "indicator": "Blue"},
		{"value": money(sum(row["expensed"] for row in rows)), "label": _("Expensed by {0}").format(frappe.format_value(as_of, {"fieldtype": "Date"})), "datatype": "Data", "indicator": "Green"},
		{"value": money(sum(row["remaining"] for row in rows)), "label": _("Remaining"), "datatype": "Data", "indicator": "Orange"},
		{"value": running, "label": _("Running"), "datatype": "Int"},
	]
	return columns, rows, None, None, cards


def per_month(filters, lines, as_of, money):
	"""Each deferred line month by month: its journal date (the month's last day, or the journal's own), amount,
	status by the date (Booked; Due: ended, not booked yet; Upcoming) and journal; one month (Month) or all, of one
	status or all."""
	booked_of = {}
	rows = []
	for line in lines:
		key = (line["voucher_type"], line["invoice"])
		if key not in booked_of:
			booked_of[key] = get_booked(*key)
		entries = [entry for entry in booked_of[key].get(line["detail"], []) if getdate(entry["posting_date"]) <= as_of]
		months = cint(line["months"])
		share = flt(flt(line["total"]) / months, 2) if months else 0
		planned = 0
		for index in range(months):
			first = getdate(add_months(getdate(line["service_start_date"]), index))
			month_end = get_last_day(first)
			amount = flt(flt(line["total"]) - planned, 2) if index == months - 1 else share
			planned += amount
			done = [entry for entry in entries if entry["month"] == first.strftime("%Y-%m")]
			status = "Booked" if done else "Due" if month_end < as_of else "Upcoming"
			rows.append(
				{
					"voucher_type": line["voucher_type"],
					"invoice": line["invoice"],
					"supplier": line.get("supplier"),
					"supplier_name": line.get("supplier_name"),
					"description": line.get("description"),
					"prepaid_account": line["prepaid_account"],
					"cost_center": line.get("cost_center"),
					"expense_account": line["expense_account"],
					"month_no": f"{index + 1}/{months}",
					"month": first.strftime("%Y-%m"),
					"journal_date": getdate(done[0]["posting_date"]) if done else month_end,
					"amount": sum(flt(entry["amount"]) for entry in done) if done else amount,
					"month_status": status,
					"journal": ", ".join(entry["journal"] for entry in done if entry["journal"]) or ("" if not done else _("On the invoice")),
				}
			)
	if filters.month:
		month = getdate(filters.month).strftime("%Y-%m")
		rows = [row for row in rows if row["month"] == month]
	if filters.month_status:
		rows = [row for row in rows if row["month_status"] == filters.month_status]
	rows.sort(key=lambda row: (row["month"], row["invoice"]))
	columns = [
		{"label": _("Voucher Type"), "fieldname": "voucher_type", "fieldtype": "Data", "hidden": 1},
		{"label": _("Document"), "fieldname": "invoice", "fieldtype": "Dynamic Link", "options": "voucher_type", "width": 150},
		{"label": _("Expense"), "fieldname": "expense_account", "fieldtype": "Link", "options": "Account", "width": 220},
		# (the journal's date is its month's last day: the month, and which of the line's it is, on its hover)
		{"label": _("Journal Date"), "fieldname": "journal_date", "fieldtype": "Date", "width": 110},
		{"label": _("Amount"), "fieldname": "amount", "fieldtype": "Currency", "width": 120},
		{"label": _("Status"), "fieldname": "month_status", "fieldtype": "Data", "width": 110},
		{"label": _("Journal"), "fieldname": "journal", "fieldtype": "Data", "width": 140},
	]
	count = lambda status: sum(1 for row in rows if row["month_status"] == status)
	cards = [
		{"value": money(sum(row["amount"] for row in rows)), "label": _("Amount"), "datatype": "Data", "indicator": "Blue"},
		{"value": count("Booked"), "label": _("Booked"), "datatype": "Int", "indicator": "Green"},
		{"value": count("Due"), "label": _("Due"), "datatype": "Int", "indicator": "Orange" if count("Due") else "Green"},
		{"value": count("Upcoming"), "label": _("Upcoming"), "datatype": "Int"},
	]
	return columns, rows, None, None, cards


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def prepaid_accounts(doctype, txt, searchfield, start, page_len, filters):
	"""The filter's choices: the prepaid accounts of Deferred Expense Settings."""
	accounts = sorted({row.prepaid_account for row in frappe.get_cached_doc("Deferred Expense Settings").accounts})
	return [[account] for account in accounts if txt.lower() in account.lower()][start : start + page_len]
