# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from imogi_finance import approval, budget_control


class AdditionalBudgetRequest(Document):
	"""More budget for a Cost Center's expense account: approved by the Approval Setting's Budget line, then its
	ERPNext Budget revised up by the amount (a new budget for the fiscal year when it has none). Cancelled once
	applied: the budget revised back down.

	Status: Draft -> Pending Approval -> Approved (the budget revised) / Rejected -> Cancelled."""

	def validate(self):
		if flt(self.amount) <= 0:
			frappe.throw(_("The additional amount must be above zero."))
		validate_account(self.account, self.company)
		validate_cost_center(self.cost_center, self.company)
		self.set_position()
		if self.docstatus == 0:
			self.status = "Draft"

	def set_position(self):
		position = budget_control.position(self.company, self.cost_center, self.account, self.posting_date)
		self.budget = position.get("budget")
		self.budget_amount = position.get("budget_amount", 0)
		self.used_amount = position.get("used", 0)
		self.remaining_amount = position.get("remaining", 0)
		self.new_budget_amount = flt(self.budget_amount) + flt(self.amount)

	def before_submit(self):
		approval.start_single(self, approval.BUDGET, self.amount)

	def on_submit(self):
		# no approver for its amount: approved at once
		if self.status == "Approved":
			self.on_approved()

	def on_approved(self):
		name = budget_control.revise(self.company, self.cost_center, self.account, self.posting_date, flt(self.amount), self)
		self.db_set("revised_budget", name)

	def before_cancel(self):
		# applied: the budget back down
		if self.revised_budget:
			budget_control.revise(self.company, self.cost_center, self.account, self.posting_date, -flt(self.amount), self)

	def on_cancel(self):
		approval.close_all(self)
		self.db_set("status", "Cancelled")

	@frappe.whitelist()
	def approve(self):
		approval.approve(self)

	@frappe.whitelist()
	def reject(self, reason: str):
		approval.reject(self, reason)


def validate_account(account, company):
	"""An expense account of the company, not a group (a budget's)."""
	details = frappe.db.get_value("Account", account, ["root_type", "is_group", "company"], as_dict=True)
	if not details or details.is_group or details.root_type != "Expense" or details.company != company:
		frappe.throw(_("{0} must be an expense account of {1}, not a group.").format(frappe.bold(account), frappe.bold(company)))


def validate_cost_center(cost_center, company):
	if frappe.db.get_value("Cost Center", cost_center, "company") != company:
		frappe.throw(_("Cost Center {0} is not of {1}.").format(frappe.bold(cost_center), frappe.bold(company)))
