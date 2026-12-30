# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate

from imogi_finance import accrual, approval


class AccrualReleaseRequest(Document):
	"""What is no longer owed of an accrual, taken back without a bill (accrual.release): its amount, why, and what confirms it,
	attached. Its amount is reserved while it waits; approved by the Approval Setting's Accrual Release Request line, its journal is
	posted. Cancelled: the journal with it, the accrual outstanding again.

	Status: Draft -> Pending Approval -> Approved (released) / Rejected -> Cancelled."""

	def validate(self):
		register = frappe.db.get_value(
			"Accrual Register",
			self.accrual_register,
			["docstatus", "company", "accrual_type", "service_name", "service_reference", "service_from", "service_to", "service_period", "cost_center", "branch", "posting_date"],
			as_dict=True,
		)
		if not register or register.docstatus != 1:
			frappe.throw(_("{0} is not an open accrual.").format(frappe.bold(self.accrual_register)))
		for field in ("company", "accrual_type", "service_name", "service_reference", "service_from", "service_to", "service_period", "cost_center", "branch"):
			self.set(field, register[field])
		accrual.check_release_allowed(self.company, self.accrual_type)
		if self.docstatus == 0:
			self.status = "Draft"
			self.journal_entry = None
			self.available_amount = accrual.available_of(self.accrual_register)
		if flt(self.release_amount) <= 0:
			frappe.throw(_("The release amount must be above zero."))
		if getdate(self.posting_date) < getdate(register.posting_date):
			frappe.throw(_("A release is not posted before its accrual."), title=_("Before Its Accrual"))
		if self.docstatus == 0:
			accrual.check_releasable(self)

	def before_submit(self):
		if not frappe.db.exists("File", {"attached_to_doctype": self.doctype, "attached_to_name": self.name}):
			frappe.throw(_("Attach what confirms it (Evidence) before submitting."), title=_("Attachment Required"))
		accrual.reserve_release(self)
		approval.start_single(self, approval.RELEASE, self.release_amount)

	def on_submit(self):
		# no approver for its amount: approved at once
		if self.status == "Approved":
			self.on_approved()

	def on_approved(self):
		accrual.release(self)

	def on_cancel(self):
		approval.close_all(self)
		accrual.restore(self)
		accrual.drop_reservation(self)
		self.db_set("status", "Cancelled")

	@frappe.whitelist()
	def approve(self):
		approval.approve(self)

	@frappe.whitelist()
	def reject(self, reason: str):
		approval.reject(self, reason)
		accrual.drop_reservation(self)
