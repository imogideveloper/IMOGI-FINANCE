import frappe
from frappe.utils import cint


def execute():
	"""Expense Requests and Purchase Invoices deferred before their Deferred Expense section: its start and months
	from their first deferred line."""
	from imogi_finance.deferred_expense import months_between

	frappe.reload_doc("imogi_finance", "doctype", "expense_request")
	for name, start, months in frappe.db.sql(
		"""select parent, min(deferred_start_date), max(deferred_periods) from `tabExpense Request Item`
		where is_deferred = 1 group by parent"""
	):
		if not cint(frappe.db.get_value("Expense Request", name, "deferred_periods")):
			frappe.db.set_value("Expense Request", name, {"deferred_start_date": start, "deferred_periods": months}, update_modified=False)
	if not frappe.db.has_column("Purchase Invoice", "deferred_periods"):
		return
	for name, start, end in frappe.db.sql(
		"""select parent, min(service_start_date), max(service_end_date) from `tabPurchase Invoice Item`
		where enable_deferred_expense = 1 and service_start_date is not null group by parent"""
	):
		if not cint(frappe.db.get_value("Purchase Invoice", name, "deferred_periods")):
			frappe.db.set_value("Purchase Invoice", name, {"deferred_start_date": start, "deferred_periods": months_between(start, end)}, update_modified=False)
