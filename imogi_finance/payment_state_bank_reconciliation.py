"""Keeps custom_payment_state (see payment_state.py) current across the one
write path doc_events hooks alone can't reach: the Bank Reconciliation Tool's
own update_clearance_date()/clear_clearing_date() set clearance_date via a
raw frappe.db.set_value()/db_set() for bulk-reconciliation performance,
neither of which fires a Payment Entry's own on_update_after_submit - exactly
the only thing that actually changes once an already-fully-allocated invoice
flips from "In Payment" to "Paid".

Same module-attribute monkeypatch pattern as deferred_expense_posting_day.py
and accounts_receivable_customer_id.py elsewhere in this app, for the same
reason: this is erpnext's own doctype module, not something hooks.py's
declarative content can reach into.

Also wraps reconcile_vouchers() itself - confirmed live (2026-12-16,
109-INV/12/2026/01523/Payment Entry 109-BCA/277695): the Bank Reconciliation
Tool's "Match against voucher" dialog's own "Reconcile" button calls
reconcile_vouchers(), which sets clearance_date via Bank Transaction's own
add_payment_entries()/allocate_payment_entries() - a THIRD write path neither
update_clearance_date() nor clear_clearing_date() ever touches, so an invoice
reconciled this way (arguably the single most common path through this tool)
stayed stuck on "In Payment" forever with no further event left to ever
recompute it."""


def apply():
	import erpnext.accounts.doctype.bank_reconciliation_tool.bank_reconciliation_tool as brt

	if getattr(brt.update_clearance_date, "__imf_payment_state_patch__", False):
		return

	original_update = brt.update_clearance_date
	original_clear = brt.clear_clearing_date
	original_reconcile_vouchers = brt.reconcile_vouchers

	def update_clearance_date(payment_document, payment_entry, account, clearance_date):
		result = original_update(payment_document, payment_entry, account, clearance_date)
		_recompute_after_clearance_change(payment_document, payment_entry)
		return result

	def clear_clearing_date(voucher_type, voucher_name):
		result = original_clear(voucher_type, voucher_name)
		_recompute_after_clearance_change(voucher_type, voucher_name)
		return result

	def reconcile_vouchers(bank_transaction_name, vouchers, is_new_voucher=False):
		result = original_reconcile_vouchers(bank_transaction_name, vouchers, is_new_voucher)
		_recompute_after_reconcile_vouchers(vouchers)
		return result

	update_clearance_date.__imf_payment_state_patch__ = True
	brt.update_clearance_date = update_clearance_date
	brt.clear_clearing_date = clear_clearing_date
	brt.reconcile_vouchers = reconcile_vouchers


def _recompute_after_clearance_change(payment_document, payment_entry):
	# Only Payment Entry is wired here - the other payment_document shapes
	# update_clearance_date() itself also supports (Sales Invoice Payment
	# rows for a POS invoice, a direct is_paid Purchase Invoice, a Journal
	# Entry) are out of scope: confirmed nothing in this codebase (every
	# OtoBitz sync, every manual flow seen so far) ever creates a payment any
	# other way - every payment here is a Payment Entry.
	if payment_document != "Payment Entry":
		return
	from imogi_finance.payment_state import recompute_for_payment_entry_by_name

	recompute_for_payment_entry_by_name(payment_entry)


def _recompute_after_reconcile_vouchers(vouchers) -> None:
	import json

	from imogi_finance.payment_state import recompute_for_payment_entry_by_name

	parsed = json.loads(vouchers) if isinstance(vouchers, str) else vouchers
	for voucher in parsed or []:
		if voucher.get("doctype") == "Payment Entry" and voucher.get("name"):
			recompute_for_payment_entry_by_name(voucher["name"])
