# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from imogi_finance.imogi_finance.doctype.budget_plan.budget_plan import CONTROLS


class BudgetControlSettings(Document):
	"""Budget Control's settings, in one place (as v15's Budget Control Settings): who may pass a budget's Stop,
	which documents are checked on submit, which budget requests are in use, a new Budget Plan's control
	actions. Only what works: no switch for what is always on (a budget reserved by its requests) or not built
	(project budgets, internal charge)."""

	def onload(self):
		# the role as ERPNext keeps it (on the company): set there by hand too
		if not self.budget_override_role:
			self.budget_override_role = frappe.db.get_value(
				"Company", frappe.defaults.get_global_default("company") or {}, "exception_budget_approver_role"
			)

	def validate(self):
		for label, check, annual, monthly in CONTROLS:
			if self.get(check) and not (self.get(annual) and self.get(monthly)):
				frappe.throw(_("Default Control Action: {0} needs its Annual and Monthly Action.").format(frappe.bold(_(label))))

	def on_update(self):
		# ERPNext's own check (Purchase Order, Invoice, Journal) reads it from the company: every company the same
		for company in frappe.get_all("Company", pluck="name"):
			if frappe.db.get_value("Company", company, "exception_budget_approver_role") != (self.budget_override_role or None):
				frappe.db.set_value("Company", company, "exception_budget_approver_role", self.budget_override_role or None)
		frappe.clear_cache()


def get(fieldname):
	"""A setting (its default while the settings were never saved)."""
	return frappe.get_cached_doc("Budget Control Settings").get(fieldname)


def is_checked(doctype):
	"""Whether a document's lines are checked against their budgets on submit."""
	field = {"Expense Request": "check_expense_request", "Administrative Payment Voucher": "check_payment_voucher"}.get(doctype)
	return not field or bool(frappe.utils.cint(get(field)))


def request_enabled(doctype):
	field = {"Additional Budget Request": "enable_additional_budget", "Budget Reclass Request": "enable_budget_reclass"}.get(doctype)
	return not field or bool(frappe.utils.cint(get(field)))


def guard_request(doc, method=None):
	"""(Additional Budget / Budget Reclass Request before_insert) none new while it is off."""
	if not request_enabled(doc.doctype):
		frappe.throw(
			_("{0} is turned off in Budget Control Settings.").format(_(doc.doctype)), title=_("Not in Use")
		)


def boot(bootinfo):
	"""For the desk: the budget requests turned off (their menus hidden)."""
	bootinfo.imf_budget_requests_off = [
		doctype for doctype in ("Additional Budget Request", "Budget Reclass Request") if not request_enabled(doctype)
	]


@frappe.whitelist()
def get_role_holders(role: str) -> dict:
	"""For the Override card: who has the role (enabled users, by name) and the role profiles that give it (a role
	added to a user of a profile by hand is lost when the user is saved: the profile's roles are set again)."""
	frappe.only_for(("System Manager", "Accounts Manager"))
	if not role:
		return {"users": [], "profiles": []}
	users = frappe.db.sql(
		"""select u.name, u.full_name, u.role_profile_name from `tabHas Role` r join `tabUser` u on u.name = r.parent
		where r.parenttype = 'User' and r.role = %s and u.enabled = 1 and u.name not in ('Administrator', 'Guest')
		order by u.full_name""",
		role,
		as_dict=True,
	)
	profiles = frappe.get_all("Has Role", {"parenttype": "Role Profile", "role": role}, pluck="parent")
	return {"users": users, "profiles": profiles}
