__version__ = "0.0.1"


def _apply_deferred_expense_posting_day():
	# Every process (web, scheduler, background worker) imports this package once at start -
	# applied here, not in hooks.py's own declarative content, so it's live everywhere
	# erpnext.accounts.deferred_revenue.get_booking_dates might run, not just requests.
	from imogi_finance.deferred_expense_posting_day import apply

	apply()


def _apply_accounts_receivable_customer_id():
	from imogi_finance.accounts_receivable_customer_id import apply

	apply()


def _apply_payment_state_bank_reconciliation():
	from imogi_finance.payment_state_bank_reconciliation import apply

	apply()


# erpnext might not be installed/importable yet at the moment this package is
# first imported - e.g. a fresh bench installing apps one at a time, where
# `bench build --app imogi_finance` (triggered right after `bench get-app`)
# runs frappe.init("")'s module-map setup before erpnext's own install step
# has happened. Reported live: this crashed that exact build with
# "ModuleNotFoundError: No module named 'erpnext'". A patch that doesn't
# apply this one time is harmless - every real process (web, scheduler,
# worker) re-imports this package on its own start, once erpnext is actually
# present, and picks the patch up then.
for _apply in (
	_apply_deferred_expense_posting_day,
	_apply_accounts_receivable_customer_id,
	_apply_payment_state_bank_reconciliation,
):
	try:
		_apply()
	except ImportError:
		pass
