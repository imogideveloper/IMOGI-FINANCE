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
declarative content can reach into."""


def apply():
	import erpnext.accounts.doctype.bank_reconciliation_tool.bank_reconciliation_tool as brt

	if getattr(brt.update_clearance_date, "__imf_payment_state_patch__", False):
		return

	original_update = brt.update_clearance_date
	original_clear = brt.clear_clearing_date

	def update_clearance_date(payment_document, payment_entry, account, clearance_date):
		result = original_update(payment_document, payment_entry, account, clearance_date)
		_recompute_after_clearance_change(payment_document, payment_entry)
		return result

	def clear_clearing_date(voucher_type, voucher_name):
		result = original_clear(voucher_type, voucher_name)
		_recompute_after_clearance_change(voucher_type, voucher_name)
		return result

	update_clearance_date.__imf_payment_state_patch__ = True
	brt.update_clearance_date = update_clearance_date
	brt.clear_clearing_date = clear_clearing_date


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
