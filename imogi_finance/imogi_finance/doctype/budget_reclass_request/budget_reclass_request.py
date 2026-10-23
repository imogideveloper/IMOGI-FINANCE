# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from imogi_finance import approval, budget_control
from imogi_finance.imogi_finance.doctype.additional_budget_request.additional_budget_request import (
	validate_account,
	validate_cost_center,
)


class BudgetReclassRequest(Document):
	"""Budget moved from one Cost Center / expense account to another (the year's total unchanged): approved by
	the Approval Setting's Budget line of the cost center both are under, then the From budget revised down and
	the To budget up (a new one when it has none). Only what From has available (not used nor reserved) can move.
	Cancelled once applied: both revised back.

	Status: Draft -> Pending Approval -> Approved (the budgets revised) / Rejected -> Cancelled."""

	def validate(self):
		if flt(self.amount) <= 0:
			frappe.throw(_("The amount to move must be above zero."))
		for side in ("from", "to"):
			validate_account(self.get(f"{side}_account"), self.company)
			validate_cost_center(self.get(f"{side}_cost_center"), self.company)
		if (self.from_cost_center, self.from_account) == (self.to_cost_center, self.to_account):
			frappe.throw(_("From and To are the same budget."))
		# the approvers: of the cost center both are under
		self.cost_center = approval.common_cost_center([self.from_cost_center, self.to_cost_center])
		self.set_position()
		if self.docstatus == 0:
			self.status = "Draft"
			self.check_enough()

	def set_position(self):
		source = budget_control.position(self.company, self.from_cost_center, self.from_account, self.posting_date)
		target = budget_control.position(self.company, self.to_cost_center, self.to_account, self.posting_date)
		self.from_budget = source.get("budget")
		self.from_budget_amount = source.get("budget_amount", 0)
		self.from_remaining = source.get("remaining", 0)
		self.to_budget = target.get("budget")
		self.to_budget_amount = target.get("budget_amount", 0)
		self.to_remaining = target.get("remaining", 0)

	def check_enough(self):
		"""From has a budget, and enough left (not used nor committed) to move."""
		if not self.from_budget:
			frappe.throw(
				_("{0} has no budget for {1} to move from.").format(frappe.bold(budget_control.short(self.from_cost_center)), frappe.bold(self.from_account)),
				title=_("No Budget"),
			)
		if flt(self.amount) > flt(self.from_remaining):
			currency = frappe.get_cached_value("Company", self.company, "default_currency")
			frappe.throw(
				_("Only {0} of the From budget is available (not used nor reserved): it cannot move {1}.").format(
					frappe.bold(frappe.utils.fmt_money(self.from_remaining, currency=currency)),
					frappe.bold(frappe.utils.fmt_money(self.amount, currency=currency)),
				),
				title=_("Not Enough Budget"),
			)

	def before_submit(self):
		approval.start_single(self, approval.BUDGET, self.amount)

	def on_submit(self):
		# no approver for its amount: approved at once
		if self.status == "Approved":
			self.on_approved()

	def on_approved(self):
		# what From has left may have changed while it waited for approval
		self.set_position()
		self.check_enough()
		source = budget_control.revise(self.company, self.from_cost_center, self.from_account, self.posting_date, -flt(self.amount), self)
		target = budget_control.revise(self.company, self.to_cost_center, self.to_account, self.posting_date, flt(self.amount), self)
		self.db_set({"from_revised_budget": source, "to_revised_budget": target})

	def before_cancel(self):
		# applied: both back
		if self.from_revised_budget:
			budget_control.revise(self.company, self.to_cost_center, self.to_account, self.posting_date, -flt(self.amount), self)
			budget_control.revise(self.company, self.from_cost_center, self.from_account, self.posting_date, flt(self.amount), self)

	def on_cancel(self):
		approval.close_all(self)
		self.db_set("status", "Cancelled")

	@frappe.whitelist()
	def approve(self):
		approval.approve(self)

	@frappe.whitelist()
	def reject(self, reason: str):
		approval.reject(self, reason)
