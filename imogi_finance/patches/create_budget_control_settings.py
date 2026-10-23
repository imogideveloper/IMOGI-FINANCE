import frappe


def execute():
	"""Budget Control Settings saved once with its defaults and the role the company has (insert-only: saved
	settings are kept)."""
	if frappe.db.exists("Singles", {"doctype": "Budget Control Settings"}):
		return
	frappe.reload_doc("imogi_finance", "doctype", "budget_control_settings")
	settings = frappe.get_single("Budget Control Settings")
	company = frappe.defaults.get_global_default("company") or frappe.db.get_value("Company", {}, "name")
	settings.budget_override_role = frappe.db.get_value("Company", company, "exception_budget_approver_role") if company else None
	settings.flags.ignore_permissions = True
	settings.save()
