# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""Open Advances: money paid or received before its invoice, and how much of it is still not set against
one. From ERPNext's Payment Ledger (a payment's part not allocated to an invoice stays against the payment
itself): down payments to suppliers and from customers (Payment Entry, Journal Entry); and the employees'
advances (HRMS Employee Advance: paid less claimed and returned). An advance left unallocated keeps the party's
balance wrong (the invoice owed in full though partly paid): the ones open longest first."""

import frappe
from frappe import _
from frappe.utils import date_diff, flt, today


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.company:
		return [], []
	rows = ledger_advances(filters) + employee_advances(filters)
	for row in rows:
		row["outstanding"] = max(flt(row["advance"]) - flt(row["used"]), 0)
		row["status"] = "Settled" if row["outstanding"] < 0.5 else "Open" if flt(row["used"]) < 0.5 else "Partly"
		row["days"] = date_diff(today(), row["posting_date"])
	if filters.status == "Open":
		rows = [row for row in rows if row["status"] != "Settled"]
	elif filters.status:
		rows = [row for row in rows if row["status"] == filters.status]
	if filters.party_type:
		rows = [row for row in rows if row["party_type"] == filters.party_type]
	if filters.party:
		rows = [row for row in rows if row["party"] == filters.party]
	rows.sort(key=lambda row: (row["status"] == "Settled", -row["days"]))
	return columns(), rows, None, None, summary(rows, filters.company)


def ledger_advances(filters):
	"""Payments with a part against themselves (not allocated) at some point: their amount, what of it went to
	invoices since, by party and account."""
	entries = frappe.db.sql(
		"""select p.voucher_type, p.voucher_no, p.party_type, p.party, p.account, min(p.posting_date) as posting_date,
			sum(case when p.against_voucher_no = p.voucher_no then p.amount_in_account_currency else 0 end) as open_amount,
			sum(case when p.against_voucher_no != p.voucher_no then p.amount_in_account_currency else 0 end) as used_amount
		from `tabPayment Ledger Entry` p
		where p.company = %(company)s and p.delinked = 0 and p.voucher_type in ('Payment Entry', 'Journal Entry')
			and p.posting_date between %(from_date)s and %(to_date)s and ifnull(p.party, '') != ''
			-- an advance: a part left against itself, or set against an invoice dated after it (reconciled later)
			and (
				exists (
					select 1 from `tabPayment Ledger Entry` s
					where s.voucher_no = p.voucher_no and s.against_voucher_no = s.voucher_no and s.delinked = 0
				)
				or exists (
					select 1 from `tabPayment Ledger Entry` s
					join `tabPayment Ledger Entry` i on i.voucher_no = s.against_voucher_no and i.against_voucher_no = i.voucher_no and i.delinked = 0
					where s.voucher_no = p.voucher_no and s.against_voucher_no != s.voucher_no and s.delinked = 0
						and i.posting_date > p.posting_date
				)
			)
			-- (an employee's advance is its Employee Advance, below: not its payment again)
			and p.voucher_no not in (
				select parent from `tabPayment Entry Reference` where reference_doctype = 'Employee Advance'
				union select parent from `tabJournal Entry Account` where reference_type = 'Employee Advance'
			)
		group by p.voucher_type, p.voucher_no, p.party_type, p.party, p.account""",
		filters,
		as_dict=True,
	)
	rows = []
	for entry in entries:
		used = abs(flt(entry.used_amount))
		rows.append(
			{
				"posting_date": entry.posting_date,
				"voucher_type": entry.voucher_type,
				"voucher_no": entry.voucher_no,
				"direction": "Received" if entry.party_type == "Customer" else "Paid",
				"party_type": entry.party_type,
				"party": entry.party,
				"party_name": party_name(entry.party_type, entry.party),
				"account": entry.account,
				"advance": abs(flt(entry.open_amount)) + used,
				"used": used,
			}
		)
	return rows


def employee_advances(filters):
	if not frappe.db.exists("DocType", "Employee Advance"):
		return []
	return [
		{
			"posting_date": row.posting_date,
			"voucher_type": "Employee Advance",
			"voucher_no": row.name,
			"direction": "Paid",
			"party_type": "Employee",
			"party": row.employee,
			"party_name": row.employee_name or row.employee,
			"account": row.advance_account,
			"advance": flt(row.paid_amount),
			"used": flt(row.claimed_amount) + flt(row.return_amount),
		}
		for row in frappe.get_all(
			"Employee Advance",
			{"company": filters.company, "docstatus": 1, "paid_amount": [">", 0], "posting_date": ["between", [filters.from_date, filters.to_date]]},
			["name", "posting_date", "employee", "employee_name", "advance_account", "paid_amount", "claimed_amount", "return_amount"],
		)
	]


def party_name(party_type, party):
	field = {"Supplier": "supplier_name", "Customer": "customer_name", "Employee": "employee_name"}.get(party_type)
	return (field and frappe.get_cached_value(party_type, party, field)) or party


def columns():
	# (one screen wide: the party's kind on its hover, the voucher without its "ACC-")
	return [
		{"label": _("Date"), "fieldname": "posting_date", "fieldtype": "Date", "width": 104},
		{"label": _("Voucher Type"), "fieldname": "voucher_type", "fieldtype": "Data", "hidden": 1},
		{"label": _("Voucher"), "fieldname": "voucher_no", "fieldtype": "Dynamic Link", "options": "voucher_type", "width": 160},
		{"label": _("Party Type"), "fieldname": "party_type", "fieldtype": "Data", "hidden": 1},
		{"label": _("Party"), "fieldname": "party", "fieldtype": "Dynamic Link", "options": "party_type", "width": 186},
		{"label": _("Advance"), "fieldname": "advance", "fieldtype": "Currency", "width": 116},
		{"label": _("Used"), "fieldname": "used", "fieldtype": "Currency", "width": 104},
		{"label": _("Outstanding"), "fieldname": "outstanding", "fieldtype": "Currency", "width": 116},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 86},
		{"label": _("Age"), "fieldname": "days", "fieldtype": "Int", "width": 70},
	]


def summary(rows, company):
	currency = frappe.get_cached_value("Company", company, "default_currency")
	open_rows = [row for row in rows if row["status"] != "Settled"]
	paid = sum(row["outstanding"] for row in open_rows if row["direction"] == "Paid")
	received = sum(row["outstanding"] for row in open_rows if row["direction"] == "Received")
	late = sum(1 for row in open_rows if row["days"] > 30)
	return [
		{"value": paid, "label": _("Paid in Advance, Not Used"), "datatype": "Currency", "currency": currency, "indicator": "Blue"},
		{"value": received, "label": _("Received in Advance, Not Used"), "datatype": "Currency", "currency": currency, "indicator": "Blue"},
		{"value": len(open_rows), "label": _("Open Advances"), "datatype": "Int"},
		{"value": late, "label": _("Open Over 30 Days"), "datatype": "Int", "indicator": "Red" if late else "Green"},
	]
