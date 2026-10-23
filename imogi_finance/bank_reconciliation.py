# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""ERPNext's Bank Reconciliation Tool with whom by name: its bank transactions and the vouchers proposed to match one
carry the party's name (party_name) beside its id, so the tool shows "PT Sinar Jaya Motor", not "2606338708"; a
transaction with no party yet, the name on the bank's statement."""

import frappe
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
