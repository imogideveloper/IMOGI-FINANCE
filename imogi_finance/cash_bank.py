# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""Cash & Bank: a cash / bank account's day from the ledger (its opening, what came in and went out, voucher by
voucher, its closing: the Cash Bank Daily Report), and the days closed by a submitted report kept as they were
printed: no Payment Entry / Journal Entry on that account is submitted or cancelled on a closed day (cancel the
day's report first, to reopen it). Only what is booked is in it."""

import frappe
from frappe import _
from frappe.utils import flt, formatdate, getdate


def opening(company, account, date):
	return flt(
		frappe.db.sql(
			"""select sum(debit - credit) from `tabGL Entry`
			where company = %s and account = %s and is_cancelled = 0 and posting_date < %s""",
			(company, account, date),
		)[0][0]
	)


def day_lines(company, account, date):
	"""The day's vouchers on the account, in the order they were posted: in, out, from / to whom, remark (a payment's
	reference, a journal's own remark)."""
	rows = frappe.db.sql(
		"""select voucher_type, voucher_no, sum(debit) as inflow, sum(credit) as outflow, min(creation) as created,
			max(party) as party, max(against) as against, max(remarks) as remark
		from `tabGL Entry`
		where company = %s and account = %s and is_cancelled = 0 and posting_date = %s
		group by voucher_type, voucher_no
		having round(sum(debit), 2) != 0 or round(sum(credit), 2) != 0
		order by created, voucher_no""",
		(company, account, date),
		as_dict=True,
	)
	for row in rows:
		row.remark = (row.remark or "").replace("\n", " ").strip()
		if row.voucher_type == "Payment Entry":
			# (its party by name; ERPNext's own remark, "Amount ... received from <id> ...", as its mode and reference)
			payment = frappe.db.get_value("Payment Entry", row.voucher_no, ["party_name", "party", "mode_of_payment", "reference_no"], as_dict=True) or {}
			row.party = payment.get("party_name") or party_name(payment.get("party")) or ""
			if row.remark.startswith("Amount "):
				row.remark = payment.get("reference_no") or payment.get("mode_of_payment") or ""
		else:
			first = (row.against or "").split(",")[0].strip()
			row.party = party_name(row.party) or party_name(first) or short(row.against)
			if row.voucher_type == "Journal Entry":
				# (its own remark, else its reference: ERPNext's ledger remark is only "Reference #... dated ...")
				journal = frappe.db.get_value("Journal Entry", row.voucher_no, ["user_remark", "cheque_no"], as_dict=True) or {}
				row.remark = (journal.get("user_remark") or "").replace("\n", " ").strip() or journal.get("cheque_no") or ""
		if row.remark.lower() in ("no remarks", "none"):
			row.remark = ""
	return rows


def party_name(party):
	"""A supplier's / customer's / employee's name ("": none of them)."""
	if not party:
		return ""
	for doctype, field in (("Supplier", "supplier_name"), ("Customer", "customer_name"), ("Employee", "employee_name")):
		name = frappe.db.get_value(doctype, party, field)
		if name:
			return name
	return ""


def short(against):
	"""The other side of a journal: its first account by name."""
	first = (against or "").split(",")[0].strip()
	return first.rsplit(" - ", 1)[0].split(" - ", 1)[-1] if " - " in first else first


def company_bank_only(doc, method=None):
	"""A Bank Account is the company's own (its bank, its ledger account): a supplier's / customer's goes on its form
	(Accounting: Bank Details), an employee's on the employee's."""
	if doc.party_type or doc.party or not doc.is_company_account:
		frappe.throw(
			_("Bank Account holds the company's own accounts only. A supplier's or customer's account goes on its form (Accounting tab, Bank Details), an employee's on the Employee."),
			title=_("Company Accounts Only"),
		)


def closed_until(account):
	"""The last day of an account closed by a submitted Cash Bank Daily Report (None: none closed)."""
	return frappe.db.sql(
		"select max(report_date) from `tabCash Bank Daily Report` where account = %s and docstatus = 1", (account,)
	)[0][0]


def accounts_of(doc):
	if doc.doctype == "Payment Entry":
		return [doc.paid_from, doc.paid_to]
	if doc.doctype == "Journal Entry":
		return [row.account for row in doc.accounts]
	return []


def check_closed_day(doc, method=None):
	"""A Payment Entry / Journal Entry on a cash / bank account's closed day: refused (submit or cancel)."""
	date = getdate(doc.posting_date)
	for account in dict.fromkeys(filter(None, accounts_of(doc))):
		until = closed_until(account)
		if until and date <= getdate(until):
			report = frappe.db.get_value("Cash Bank Daily Report", {"account": account, "docstatus": 1, "report_date": until}, "name")
			frappe.throw(
				_("{0} is closed up to {1} (Cash Bank Daily Report {2}): nothing is posted or cancelled on it on {3}. Post it on an open day, or ask finance to cancel the day's report first.").format(
					frappe.bold(account), formatdate(until), frappe.bold(report), formatdate(date)
				),
				title=_("Day Closed"),
			)
