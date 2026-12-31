# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from imogi_finance import approval, cg_special
from imogi_finance import cg_clearing as clearing
from imogi_finance import customer_guarantee as cg


class CGClearing(Document):
	"""Money of a CG Register given its owner. To a customer's invoices, or as their advance (cg_clearing.py): its Payment Entry posted from
	the CG account. Other Receipt, Internal Transfer, Refund (cg_special.py): approved first, its amount reserved meanwhile. Cancelled, what
	it posted is cancelled and the money waits on the register again; on a closed day it is reversed instead.

	Status: Draft -> Posted -> Cancelled / Reversed; an approved one Draft -> Pending Approval (a refund: Waiting for Payment) -> Posted, or
	Rejected."""

	@property
	def is_special(self):
		return self.clearing_type in cg_special.SPECIAL

	def onload(self):
		# (an invoice cancelled or its payment unreconciled: what was put on it is the customer's advance now)
		if self.status == "Posted" and self.payment_entry and self.clearing_type == clearing.INVOICE:
			self.set_onload("detached", clearing.detached_from(self))
		self.set_onload("closed", cg_special.is_closed(self))
		self.set_onload("same_payment", clearing.describe_payment(self.duplicate_of))

	def validate(self):
		if self.docstatus == 0:
			clearing.fill(self)

	def before_submit(self):
		clearing.lock(self)
		if self.is_special:
			return cg_special.ask(self)
		if self.duplicate_of and not (self.proceed_reason or "").strip():
			frappe.throw(
				_("{0} is a payment of this customer of the same amount, not matched with the bank yet: it may be this very money. If so, cancel {1} and match the bank transaction with it. If not, say why in Reason to Continue.").format(
					frappe.bold(self.duplicate_of), frappe.bold(self.cg_register)
				),
				title=_("Possible Match"),
			)
		self.status = "Posted"

	def on_submit(self):
		if self.is_special:
			return cg_special.asked(self)
		self.db_set("payment_entry", clearing.make_payment(self).name)
		register = clearing.move(self.cg_register, cleared=flt(self.clearing_amount))
		cg.log(register, "Cleared", self.clearing_amount, clearing.describe_target(self), self.name)

	def on_approved(self):
		cg_special.post(self)

	def before_cancel(self):
		if self.status == "Reversed":
			frappe.throw(_("{0} is reversed already.").format(frappe.bold(self.name)))
		# (what it holds of its register, given back once it is cancelled)
		self.flags.held = self.status
		if self.is_special:
			cg_special.cancel(self)
		else:
			clearing.cancel_payment(self)

	def on_cancel(self):
		approval.close_all(self)
		self.db_set("status", "Cancelled")
		held, amount = self.flags.held, flt(self.clearing_amount)
		if held == "Posted":
			register = clearing.move(self.cg_register, cleared=-amount)
		elif held in cg_special.WAITING:
			register = clearing.move(self.cg_register, reserved=-amount)
		else:
			return
		cg.log(register, "Clearing Cancelled", amount, cg_special.describe(self) if self.is_special else clearing.describe_target(self), self.name)

	def on_discard(self):
		self.db_set("status", "Cancelled")

	@frappe.whitelist()
	def approve(self):
		approval.approve(self)

	@frappe.whitelist()
	def reject(self, reason: str):
		approval.reject(self, reason)
		cg_special.rejected(self)

	@frappe.whitelist()
	def reverse(self, reason: str):
		cg_special.reverse_clearing(self, reason)
