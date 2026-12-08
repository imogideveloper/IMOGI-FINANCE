# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""ERPNext's Bank Reconciliation Tool with whom by name: its bank transactions and the vouchers proposed to match one
carry the party's name (party_name) beside its id, so the tool shows "PT Sinar Jaya Motor", not "2606338708"; a
transaction with no party yet, the name on the bank's statement.

And its "Closing Balance as per Bank Statement" filled from the statement that was imported, so that its "Difference"
means what it says -- see statement_balance at the foot of this file.

And a cost center on the Journal Entry its "Create Voucher" tab makes -- see create_journal_entry_bts."""

import json

import frappe
from frappe import _
from frappe.utils import flt, getdate
from erpnext.accounts.doctype.bank_reconciliation_tool import bank_reconciliation_tool as tool

from imogi_finance.cash_bank import party_name


@frappe.whitelist()
def get_bank_transactions(bank_account: str, from_date=None, to_date=None, all_transactions: bool = False):
	transactions = tool.get_bank_transactions(bank_account, from_date, to_date, all_transactions)
	statement_names = dict(
		frappe.get_all(
			"Bank Transaction", {"name": ["in", [row.name for row in transactions]]}, ["name", "bank_party_name"], as_list=True
		)
	) if transactions else {}
	for row in transactions:
		row["party_name"] = party_name(row.get("party")) or statement_names.get(row.name) or ""
	return transactions


@frappe.whitelist()
def get_linked_payments(
	bank_transaction_name,
	document_types=None,
	from_date=None,
	to_date=None,
	filter_by_reference_date=None,
	from_reference_date=None,
	to_reference_date=None,
):
	vouchers = tool.get_linked_payments(
		bank_transaction_name, document_types, from_date, to_date, filter_by_reference_date, from_reference_date, to_reference_date
	)
	for row in vouchers or []:
		row["party_name"] = party_name(row.get("party")) or ""
	return vouchers


# The statuses in which an import's lines are actually in ERPNext. A statement that was only uploaded says what the
# bank's balance is, but none of its transactions are here yet, so comparing the two would report a difference that
# is simply the un-imported file -- worse than reporting nothing.
IMPORTED = ("Success", "Partial Success")


@frappe.whitelist()
def statement_balance(bank_account: str, to_date: str) -> dict | None:
	"""The closing balance of the last statement imported for this account on or before `to_date`.

	The Bank Reconciliation Tool's "Closing Balance as per Bank Statement" is a plain input nobody fills in, and its
	"Difference" card is that input minus the ERP balance -- so an untouched tool reports the entire bank balance as a
	difference. The number it wants is already in the house: it is the balance the imported statement ends at.
	"""
	frappe.has_permission("Bank Statement Import", throw=True)
	rows = frappe.get_all(
		"Bank Statement Import",
		filters={
			"bank_account": bank_account,
			"status": ["in", IMPORTED],
			"statement_to": ["<=", getdate(to_date)],
		},
		fields=["name", "statement_from", "statement_to", "statement_closing"],
		order_by="statement_to desc, creation desc",
		limit=1,
	)
	if not rows:
		return None

	row = rows[0]
	closing = flt(row.statement_closing)
	if not closing:
		# imported before the balance was kept on the document: read it off the file, once
		from imogi_finance.bank_statement import bank_file_preview

		closing = flt((bank_file_preview(row.name) or {}).get("totals", {}).get("closing"))
		if closing:
			frappe.db.set_value("Bank Statement Import", row.name, "statement_closing", closing, update_modified=False)
	if not closing:
		return None

	return {
		"closing": closing,
		"import": row.name,
		"from_date": row.statement_from,
		"to_date": row.statement_to,
		# whether the two sides of the comparison are even as of the same day: the tool defaults its own end date to
		# today, which is usually later than the statement, and then a difference is only the days in between
		"same_day": getdate(row.statement_to) == getdate(to_date),
	}


@frappe.whitelist()
def create_journal_entry_bts(
	bank_transaction_name: str | int,
	reference_number: str | int | None = None,
	reference_date=None,
	posting_date=None,
	entry_type: str | None = None,
	second_account: str | int | None = None,
	mode_of_payment: str | None = None,
	party_type: str | None = None,
	party: str | int | None = None,
	cost_center: str | None = None,
	allow_edit: bool | int | None = None,
):
	"""ERPNext's "Create Voucher" Journal Entry, with the cost center the person reconciling chose.

	ERPNext's own version cannot be told one: its dialog shows a Cost Center field for a Payment Entry only, and the
	function has no such argument -- it fills both lines with `get_default_cost_center(company)` and nothing else. A
	company with no default (ours) therefore cannot book a bank charge at all: the account is Profit and Loss, the
	cost center comes out empty and the Journal Entry is refused on validation. A company-wide default would answer
	that by quietly sending every bank charge to one place, which is the wrong answer for a company that keeps a cost
	center per outlet.

	None of ERPNext's work is repeated here. `allow_edit` makes its function return the entry **unsaved**, so that is
	the seam: its currency handling, its debits and credits and its account rows are taken as they are, the cost
	center it had no way to ask for is filled in, and then the document is saved and reconciled exactly as it would
	have been. Rows that already carry a cost center are left alone.
	"""
	entry = tool.create_journal_entry_bts(
		bank_transaction_name,
		reference_number=reference_number,
		reference_date=reference_date,
		posting_date=posting_date,
		entry_type=entry_type,
		second_account=second_account,
		mode_of_payment=mode_of_payment,
		party_type=party_type,
		party=party,
		allow_edit=True,
	)

	if cost_center:
		for row in entry.accounts:
			if not row.cost_center:
				row.cost_center = cost_center

	imf_use_unallocated(entry, bank_transaction_name)

	# the caller asked for the form instead of a posted entry: hand it over with the cost center already on it
	if allow_edit:
		return entry

	entry.insert()
	entry.submit()

	vouchers = json.dumps(
		[
			{
				"payment_doctype": "Journal Entry",
				"payment_name": entry.name,
				# what the entry was actually written for, which is what it can be allocated against
				"amount": imf_left_to_match(bank_transaction_name),
			}
		]
	)
	return tool.reconcile_vouchers(bank_transaction_name, vouchers, is_new_voucher=True)


def imf_left_to_match(bank_transaction_name):
	"""What of a bank transaction is still unmatched, and so what a voucher made for it is worth."""
	# unallocated_amount is kept by ERPNext on the transaction itself and starts out as the whole of
	# it, so 0 here means fully matched -- never "unknown". Falling back to the full amount on 0 would
	# hand the whole transaction out a second time; callers guard against 0 instead.
	return flt(frappe.db.get_value("Bank Transaction", bank_transaction_name, "unallocated_amount"))


def imf_use_unallocated(entry, bank_transaction_name):
	"""Write the entry for what is left to match rather than for the whole transaction.

	ERPNext's create_journal_entry_bts reads only `deposit` and `withdrawal` and puts that figure on
	both lines. On a transaction already part matched that is simply the wrong number: a 1.127.500
	withdrawal with 500 still unallocated produced a journal posting 1.127.500 to the account being
	squared off -- two thousand times the amount owed, straight into the ledger.

	This is ERPNext's own inconsistency rather than a rule of the tool: the Payment Entry version
	beside it (create_payment_entry_bts) uses unallocated_amount, and so does the bulk path
	(create_bank_entry_and_reconcile). Only the Journal Entry one does not.

	The figures are replaced where they match the full amount, not scaled by a ratio: the two lines
	carry that one figure and an exact substitution cannot leave a rounding difference behind to
	unbalance the entry.
	"""
	transaction = frappe.db.get_value(
		"Bank Transaction",
		bank_transaction_name,
		["deposit", "withdrawal", "unallocated_amount"],
		as_dict=True,
	)
	full = flt(transaction.deposit) or flt(transaction.withdrawal)
	left = flt(transaction.unallocated_amount)
	if left <= 0:
		frappe.throw(
			_("Bank Transaction {0} is already matched in full, so there is nothing left to make a voucher for.").format(
				frappe.bold(str(bank_transaction_name))
			),
			title=_("Nothing Left to Match"),
		)
	if left == full:
		return
	for row in entry.accounts:
		for field in ("debit", "credit", "debit_in_account_currency", "credit_in_account_currency"):
			if flt(row.get(field)) == full:
				row.set(field, left)
