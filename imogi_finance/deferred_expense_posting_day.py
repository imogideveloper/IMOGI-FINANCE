"""Deferred Expense: Deferred Expense Settings' own Posting Day applied to ERPNext's own Process
Deferred Accounting too (Purchase Invoice's "Enable Deferred Expense"), not just Payment Voucher's
own booking (deferred_expense.book_voucher_months).

Reported live: Posting Day fixed the Payment Voucher path, but a Purchase Invoice made from an
Expense Request's deferred line still always posted its monthly share on the calendar month's last
day regardless - erpnext.accounts.deferred_revenue.get_booking_dates() computes each period's own
end as get_last_day(start_date), unconditionally, with no Posting Day of its own to read; passing a
different `posting_date` to Process Deferred Accounting (confirmed live) only changes how far
processing is allowed to run, never which day each period's own GL entry lands on.

No clean hook exists to change that one line without copying the whole function, so this wraps it
instead: call the original first (every other rule - clamping to service_end_date, a stop date, or
the run's own posting_date; whether this is the deferral's last entry - stays exactly as ERPNext
already computes it), then, only for a ordinary (not-yet-final) period of a Purchase Invoice
("Expense" - Sales Invoice/deferred revenue is never touched), replace its natural month-end with
the next Posting Day on or after the period's own start, if one is set - then re-apply those same
clamps against that new end, since swapping the day can itself now trigger one of them (push past
the deferral's own end, a stop date, or how far this run was asked to go).

Monkeypatching the module's own function reference (not editing deferred_revenue.py) is what makes
book_deferred_income_or_expense (same file, same module globals) actually pick this up: it calls
get_booking_dates(...) as a bare name resolved from its module's own globals at call time, which is
exactly what's being replaced here - nothing about editing erpnext's own source is needed, and
nothing here survives a `bench update` reverting any erpnext file, because none is changed."""

import frappe
from frappe.utils import add_months, get_first_day, get_last_day, getdate


def apply():
	import erpnext.accounts.deferred_revenue as deferred_revenue

	if getattr(deferred_revenue.get_booking_dates, "__imf_posting_day_patch__", False):
		return
	original = deferred_revenue.get_booking_dates

	def get_booking_dates(doc, item, posting_date=None, prev_posting_date=None):
		start_date, end_date, last_gl_entry = original(doc, item, posting_date, prev_posting_date)
		if doc.doctype == "Sales Invoice" or last_gl_entry or not end_date:
			return start_date, end_date, last_gl_entry

		custom_end = next_posting_day(start_date)
		if custom_end == end_date:
			return start_date, end_date, last_gl_entry

		# The same clamps original's own month-end was already about to go through - re-applied
		# here since a different day can itself now cross one of them.
		last_gl_entry = False
		if custom_end >= item.service_end_date:
			custom_end, last_gl_entry = item.service_end_date, True
		elif item.service_stop_date and custom_end >= item.service_stop_date:
			custom_end, last_gl_entry = item.service_stop_date, True
		resolved_posting_date = getdate(posting_date) if posting_date else getdate(frappe.utils.today())
		if custom_end > resolved_posting_date:
			custom_end = resolved_posting_date
		if getdate(start_date) <= getdate(custom_end):
			return start_date, custom_end, last_gl_entry
		return None, None, None

	get_booking_dates.__imf_posting_day_patch__ = True
	deferred_revenue.get_booking_dates = get_booking_dates


def next_posting_day(start_date):
	"""The next Posting Day (Deferred Expense Settings - a Date, only its day of the month is
	used) on or after a period's own start, clamped to a short month's own last day; the start
	date's own natural month-end when Posting Day is blank."""
	from imogi_finance.imogi_finance.doctype.deferred_expense_settings.deferred_expense_settings import posting_day_of_month

	day = posting_day_of_month()
	if not day:
		return get_last_day(start_date)
	start_date = getdate(start_date)

	this_month_end = get_last_day(start_date)
	candidate = start_date.replace(day=min(day, this_month_end.day))
	if candidate >= start_date:
		return candidate

	next_month_start = add_months(get_first_day(start_date), 1)
	next_month_end = get_last_day(next_month_start)
	return next_month_start.replace(day=min(day, next_month_end.day))
