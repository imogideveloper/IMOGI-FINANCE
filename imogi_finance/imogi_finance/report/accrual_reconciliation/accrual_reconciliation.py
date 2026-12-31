# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""Accrual Reconciliation: each accrued liability account by a date, the ledger's balance against what the Accrual Register
has outstanding on it. The account may be used by other journals too (payroll's, a manual one): those are listed apart, as
Outside Register, so the difference is the register's own. Under each account its accruals by type; its vouchers outside the
register when asked for (Unregistered)."""

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, today


def execute(filters=None):
	filters = frappe._dict(filters or {})
	columns = [
		{"label": _("Account / Accrual Type"), "fieldname": "label", "fieldtype": "Data", "width": 330},
		{"label": _("Voucher Type"), "fieldname": "voucher_type", "fieldtype": "Data", "hidden": 1},
		{"label": _("Voucher"), "fieldname": "voucher_no", "fieldtype": "Dynamic Link", "options": "voucher_type", "hidden": 1},
		{"label": _("Accruals"), "fieldname": "count", "fieldtype": "Int", "width": 90},
		{"label": _("Accrual Register"), "fieldname": "outstanding", "fieldtype": "Currency", "width": 145},
		{"label": _("General Ledger"), "fieldname": "ledger", "fieldtype": "Currency", "width": 145},
		{"label": _("Outside Register"), "fieldname": "outside", "fieldtype": "Currency", "width": 145},
		{"label": _("Difference"), "fieldname": "difference", "fieldtype": "Currency", "width": 120},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "hidden": 1},
	]
	if not filters.company:
		return columns, []
	as_of = getdate(filters.as_of_date or today())
	rows = []
	for account in accounts_of(filters.company, filters.accrued_account):
		rows += reconcile(filters.company, account, as_of, cint(filters.outside_register))
	# (a column only when an account has anything there; what does not match is said by its Difference, in red)
	next(column for column in columns if column["fieldname"] == "outside")["hidden"] = cint(not any(flt(row.get("outside")) for row in rows))
	return columns, rows, None, None, summary([row for row in rows if not row["indent"]], filters.company)


def summary(accounts, company):
	currency = frappe.get_cached_value("Company", company, "default_currency")
	total = lambda field: flt(sum(flt(row[field]) for row in accounts), 2)
	difference = total("difference")
	# (one account's difference is not made up for by another's)
	wrong = any(row["status"] == "Unmatched" for row in accounts)
	cards = [
		{"label": _("General Ledger"), "value": total("ledger"), "datatype": "Currency", "currency": currency, "indicator": "Blue"},
		{"label": _("Accrual Register"), "value": total("outstanding"), "datatype": "Currency", "currency": currency, "indicator": "Blue"},
		{"label": _("Outside Register"), "value": total("outside"), "datatype": "Currency", "currency": currency},
		{"label": _("Difference"), "value": difference, "datatype": "Currency", "currency": currency, "indicator": "Red" if wrong else "Green"},
	]
	return [card for card in cards if card["value"] or card["label"] != _("Outside Register")]


def accounts_of(company, account=None):
	if account:
		return [account]
	return sorted(
		set(frappe.get_all("Accrual Type", {"company": company}, pluck="accrued_account"))
		| set(frappe.get_all("Accrual Register", {"company": company, "docstatus": 1}, pluck="accrued_account"))
	)


def reconcile(company, account, as_of, list_outside=False):
	"""The account's row, its accruals by type, then the vouchers that do not agree with the register, and those outside it."""
	registers = frappe.get_all(
		"Accrual Register",
		{"company": company, "accrued_account": account, "docstatus": 1, "posting_date": ["<=", as_of]},
		["name", "amount", "journal_entry", "accrual_type"],
	)
	allocations = frappe.get_all(
		"Accrual Allocation",
		{"accrual_register": ["in", [r.name for r in registers] or [""]], "status": "Active", "posting_date": ["<=", as_of]},
		["allocated_amount", "journal_entry", "reference_name", "accrual_register", "allocation_type"],
	)
	for row in allocations:
		if row.allocation_type == "Adjustment":
			# (the estimate itself, more or less of it)
			row.allocated_amount = -flt(row.allocated_amount)
	# what the register says each voucher did to the account
	expected = {}
	for row in registers:
		expected[row.journal_entry] = expected.get(row.journal_entry, 0) + flt(row.amount)
	recognising = set(expected)
	for row in allocations:
		voucher = row.journal_entry or row.reference_name
		expected[voucher] = expected.get(voucher, 0) - flt(row.allocated_amount)
	ledger = {
		row.voucher_no: row
		for row in frappe.db.sql(
			"""select voucher_type, voucher_no, sum(credit) - sum(debit) as amount from `tabGL Entry`
			where company = %s and account = %s and posting_date <= %s and is_cancelled = 0 group by voucher_type, voucher_no""",
			(company, account, as_of),
			as_dict=True,
		)
	}
	outside, wrong = [], []
	for voucher in {**ledger, **expected}:
		booked = ledger.get(voucher)
		rest = flt(flt(booked and booked.amount) - flt(expected.get(voucher)), 2)
		if not rest:
			continue
		# a journal with more accrued than is registered of it: the rest is outside, not a difference
		(outside if voucher not in expected or (voucher in recognising and rest > 0) else wrong).append(
			{"voucher_type": booked.voucher_type if booked else "Journal Entry", "voucher_no": voucher, "amount": rest}
		)
	left = {r.name: flt(r.amount) for r in registers}
	for row in allocations:
		left[row.accrual_register] = flt(left[row.accrual_register] - flt(row.allocated_amount), 2)
	kinds = {}
	for r in registers:
		if left[r.name]:
			kinds.setdefault(r.accrual_type, []).append(left[r.name])
	recognised = sum(flt(r.amount) for r in registers)
	settled = sum(flt(r.allocated_amount) for r in allocations)
	balance = flt(sum(flt(row.amount) for row in ledger.values()), 2)
	apart = flt(sum(row["amount"] for row in outside), 2)
	difference = flt(balance - apart - (recognised - settled), 2)
	rows = [
		{
			"label": account, "account": account, "indent": 0, "count": sum(map(len, kinds.values())), "recognised": recognised, "settled": settled,
			"outstanding": flt(recognised - settled, 2), "ledger": balance, "outside": apart, "difference": difference,
			"status": "Unmatched" if difference or wrong else "Matched",
		}
	]  # fmt: skip
	names = dict(frappe.get_all("Accrual Type", fields=["name", "type_name"], as_list=True))
	for kind, amounts in sorted(kinds.items()):
		rows.append({"label": names.get(kind, kind), "accrual_type": kind, "indent": 1, "count": len(amounts), "outstanding": flt(sum(amounts), 2)})
	for found, field in ((wrong, "difference"), (outside if list_outside else [], "outside")):
		for row in sorted(found, key=lambda r: r["voucher_no"]):
			rows.append(
				{"label": row["voucher_no"], "voucher_type": row["voucher_type"], "voucher_no": row["voucher_no"], "indent": 1, field: row["amount"]}
			)
	return rows
