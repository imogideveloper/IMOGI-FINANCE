__version__ = "0.0.1"


def _apply_deferred_expense_posting_day():
	# Every process (web, scheduler, background worker) imports this package once at start -
	# applied here, not in hooks.py's own declarative content, so it's live everywhere
	# erpnext.accounts.deferred_revenue.get_booking_dates might run, not just requests.
	from imogi_finance.deferred_expense_posting_day import apply

	apply()


_apply_deferred_expense_posting_day()


def _apply_accounts_receivable_customer_id():
	from imogi_finance.accounts_receivable_customer_id import apply

	apply()


_apply_accounts_receivable_customer_id()


def _apply_payment_state_bank_reconciliation():
	from imogi_finance.payment_state_bank_reconciliation import apply

	apply()


_apply_payment_state_bank_reconciliation()
