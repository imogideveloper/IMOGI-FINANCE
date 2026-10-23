import frappe

from imogi_finance.setup import BUDGET_OVERRIDE_ROLE, ensure_role


def execute():
	"""Budget Override as each company's Exception Budget Approver Role (who may submit past a budget's Stop,
	warned only), where none is set: once (a role chosen later is kept)."""
	ensure_role(BUDGET_OVERRIDE_ROLE, "Submits past a budget's Stop, warned only (Company: Exception Budget Approver Role)")
	for company in frappe.get_all("Company", {"exception_budget_approver_role": ["in", ["", None]]}, pluck="name"):
		frappe.db.set_value("Company", company, "exception_budget_approver_role", BUDGET_OVERRIDE_ROLE, update_modified=False)
