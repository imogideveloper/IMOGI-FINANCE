# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""CG Reconciliation: the CG account by a date, the ledger's balance against what the CG Register has outstanding on it, its bank
accounts under it. Unregistered: the vouchers that explain a difference, those on the account no register or clearing made, and those
not agreeing with it."""

import frappe
from frappe import _
from frappe.utils import cint, flt, fmt_money, getdate, today

from imogi_finance import customer_guarantee as cg
from imogi_finance.imogi_finance.report.cg_aging.cg_aging import clearings_on, outstanding_on


def execute(filters=None):
	filters = frappe._dict(filters or {})
	listed = cint(filters.outside_register)
	columns = [
		{"label": _("Account / Received In"), "fieldname": "label", "fieldtype": "Data", "width": 420},
		{"label": _("CG"), "fieldname": "count", "fieldtype": "Int", "width": 70},
		{"label": _("CG Register"), "fieldname": "register", "fieldtype": "Currency", "width": 150},
		{"label": _("General Ledger"), "fieldname": "ledger", "fieldtype": "Currency", "width": 150},
		{"label": _("Difference"), "fieldname": "difference", "fieldtype": "Currency", "width": 140},
	]
	if listed:
		columns = [
			{"label": _("Voucher Type"), "fieldname": "voucher_type", "fieldtype": "Data", "hidden": 1},
			{"label": _("Date"), "fieldname": "posting_date", "fieldtype": "Date", "width": 110},
			{"label": _("Document"), "fieldname": "voucher_no", "fieldtype": "Dynamic Link", "options": "voucher_type", "width": 190},
			{"label": _("CG Account"), "fieldname": "account", "fieldtype": "Link", "options": "Account", "width": 200},
			{"label": _("Remarks"), "fieldname": "remarks", "fieldtype": "Data", "width": 260},
			{"label": _("Unregistered"), "fieldname": "amount", "fieldtype": "Currency", "width": 150},
		]
	if not filters.company:
		return columns, []
	as_of = getdate(filters.as_of_date or today())
	registers = outstanding_on(filters.company, as_of)
	accounts = {row.cg_account for row in registers} | ({cg.settings(filters.company).cg_account} - {None, ""})
	rows, vouchers = [], []
	for account in sorted(accounts):
		found, explained = reconcile(filters.company, account, as_of, [row for row in registers if row.cg_account == account])
		rows += found
		vouchers += explained
	return columns, vouchers if listed else rows, None, None, summary([row for row in rows if row.get("is_account")], filters.company)


def summary(accounts, company):
	currency = frappe.get_cached_value("Company", company, "default_currency")
	money = lambda field: fmt_money(flt(sum(flt(row[field]) for row in accounts), 2), 0, currency)
	# (one account's difference is not made up for by another's)
	wrong = any(row["difference"] for row in accounts)
	return [
		{"label": _("General Ledger"), "value": money("ledger"), "datatype": "Data", "indicator": "Blue"},
		{"label": _("CG Register"), "value": money("register"), "datatype": "Data", "indicator": "Blue"},
		{"label": _("Difference"), "value": money("difference"), "datatype": "Data", "indicator": "Red" if wrong else "Green"},
	]


def reconcile(company, account, as_of, registers):
	"""The account's row and its bank accounts'; and the vouchers whose amount on it is not what the register says."""
	expected = {}

	def expect(voucher, amount):
		expected[voucher] = expected.get(voucher, 0) + flt(amount)

	for row in registers:
		expect(row.journal_entry, row.original_amount)
		if row.back:
			expect(row.reversal_journal, -flt(row.original_amount))
	for row in clearings_on([row.name for row in registers], as_of):
		expect(row.payment_entry or row.journal_entry, -flt(row.clearing_amount))
		if row.back:
			expect(row.reversal_journal, row.clearing_amount)
	ledger = {
		row.voucher_no: row
		for row in frappe.db.sql(
			"""select voucher_type, voucher_no, min(posting_date) as posting_date, max(remarks) as remarks, sum(credit) - sum(debit) as amount
			from `tabGL Entry` where company = %s and account = %s and posting_date <= %s and is_cancelled = 0 group by voucher_type, voucher_no""",
			(company, account, as_of),
			as_dict=True,
		)
	}
	vouchers = []
	for voucher in {**ledger, **expected}:
		booked = ledger.get(voucher)
		rest = flt(flt(booked and booked.amount) - flt(expected.get(voucher)), 2)
		if rest:
			kind = booked.voucher_type if booked else "Journal Entry" if frappe.db.exists("Journal Entry", voucher) else "Payment Entry"
			vouchers.append({"posting_date": booked and booked.posting_date, "voucher_type": kind, "voucher_no": voucher, "account": account, "remarks": booked and booked.remarks, "amount": rest})
	vouchers.sort(key=lambda row: (str(row["posting_date"] or ""), row["voucher_no"]))
	banks = {}
	for row in registers:
		if row.outstanding:
			banks.setdefault(row.bank_ledger or _("Not Known"), []).append(row.outstanding)
	register = flt(sum(row.outstanding for row in registers), 2)
	balance = flt(sum(flt(row.amount) for row in ledger.values()), 2)
	rows = [{"label": account, "is_account": 1, "indent": 0, "count": sum(map(len, banks.values())), "register": register, "ledger": balance, "difference": flt(balance - register, 2)}]
	for bank, amounts in sorted(banks.items()):
		rows.append({"label": bank, "received_in": bank, "indent": 1, "count": len(amounts), "register": flt(sum(amounts), 2)})
	return rows, vouchers
