# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate


class DeferredExpenseSettings(Document):
	"""Which expense accounts can be deferred (paid in advance, expensed over months) and where each waits
	meanwhile: its prepaid account, one per kind (rent, insurance, permits...), so the balance sheet shows them
	apart. An Expense Request's line on one of them can be deferred; its Purchase Invoice books it to the
	prepaid account, ERPNext's Process Deferred Accounting moves it to the expense month by month."""

	def validate(self):
		seen = set()
		for row in self.accounts:
			if row.expense_account in seen:
				frappe.throw(_("Row {0}: {1} is in the table already.").format(row.idx, frappe.bold(row.expense_account)))
			seen.add(row.expense_account)
			expense = frappe.db.get_value("Account", row.expense_account, ["root_type", "is_group"], as_dict=True)
			prepaid = frappe.db.get_value("Account", row.prepaid_account, ["root_type", "is_group", "company"], as_dict=True)
			if not expense or expense.root_type != "Expense" or expense.is_group:
				frappe.throw(_("Row {0}: {1} is not an expense account (a ledger, not a group).").format(row.idx, frappe.bold(row.expense_account)))
			if not prepaid or prepaid.root_type != "Asset" or prepaid.is_group:
				frappe.throw(_("Row {0}: {1} is not an asset account (a ledger, not a group).").format(row.idx, frappe.bold(row.prepaid_account)))
			if frappe.db.get_value("Account", row.expense_account, "company") != prepaid.company:
				frappe.throw(_("Row {0}: the two accounts are of different companies.").format(row.idx))
			if (row.default_periods or 0) < 1:
				row.default_periods = 12


def deferrable(expense_account):
	"""The deferral of an expense account: {prepaid_account, default_periods}, or None (not deferrable, or the
	feature off)."""
	settings = frappe.get_cached_doc("Deferred Expense Settings")
	if not settings.enable_deferred_expense:
		return None
	row = next((row for row in settings.accounts if row.expense_account == expense_account and not row.disabled), None)
	return frappe._dict(prepaid_account=row.prepaid_account, default_periods=row.default_periods or 12) if row else None


@frappe.whitelist()
def get_deferrable(expense_account: str) -> dict | None:
	frappe.has_permission("Expense Request", "read", throw=True)
	return deferrable(expense_account)


@frappe.whitelist()
def get_posting_day() -> int:
	"""Its day of the month (0: unset, the month's last day everywhere that reads this) - for the
	Deferred tab's own planned schedule (imogi_finance/public/js/deferred_expense.js) to show the
	same day the real booking (deferred_expense.book_voucher_months, deferred_expense_posting_day's
	own patch of ERPNext's Process Deferred Accounting) already uses."""
	frappe.has_permission("Expense Request", "read", throw=True)
	return posting_day_of_month()


def posting_day_of_month() -> int:
	"""Posting Day's day of the month, 0 when blank. Read raw from Singles: get_single_value casts a blank
	Date to date(1, 1, 1), which is truthy and would post every month on the 1st instead of its last day."""
	value = frappe.db.sql(
		"select value from tabSingles where doctype = 'Deferred Expense Settings' and field = 'posting_day'"
	)
	value = value[0][0] if value else None
	return getdate(value).day if value else 0
