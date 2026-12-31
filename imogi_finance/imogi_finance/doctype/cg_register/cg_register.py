# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import date_diff, flt, today

from imogi_finance import cg_special
from imogi_finance import customer_guarantee as cg


class CGRegister(Document):
	"""Money received from a sender not known yet: taken from its Bank Transaction and booked on the CG account until its owner is
	found (customer_guarantee.py). Submitted, its journal is posted and the bank transaction reconciled with it; cancelled, both undone.

	Status: Draft -> Open -> Partially Cleared -> Cleared, or Reversed / Cancelled."""

	@property
	def aging_days(self):
		"""Since the money came in, while some of it still waits."""
		if not self.transaction_date or self.docstatus == 2 or (self.docstatus == 1 and flt(self.outstanding_amount) <= 0):
			return 0
		return max(date_diff(today(), self.transaction_date), 0)

	@property
	def bank_status(self):
		return cg.bank_status(self.bank_transaction) if self.source == cg.BANK else None

	def onload(self):
		late = cg.settings(self.company).aging_alert_days if self.company else 0
		self.set_onload("late", late if late and self.docstatus == 1 and self.aging_days > late else 0)
		if self.docstatus == 1 and flt(self.outstanding_amount) > flt(self.reserved_amount):
			self.set_onload("suggestions", cg.suggestions(self))
		self.set_onload("closed", cg_special.is_closed(self))

	def validate(self):
		if self.docstatus == 0:
			cg.fill(self)

	def before_submit(self):
		cg.lock(self)
		if self.source == cg.CASH and not self.evidence and not frappe.db.exists("File", {"attached_to_doctype": self.doctype, "attached_to_name": self.name}):
			frappe.throw(_("Attach what shows the cash was received (Evidence): no bank statement does."), title=_("Attachment Required"))
		if self.source != cg.EXISTING and cg.similar_to(self) and not (self.proceed_reason or "").strip():
			frappe.throw(
				_("A voucher or transfer of the same amount may be this very money (Possible Match). If it is not, say why in Reason to Continue."),
				title=_("Possible Match"),
			)
		self.status = "Open"
		self.outstanding_amount = self.original_amount

	def on_submit(self):
		cg.receive(self)

	def before_cancel(self):
		if self.status == "Reversed":
			frappe.throw(_("{0} is reversed already.").format(frappe.bold(self.name)))
		if flt(self.cleared_amount) or flt(self.reserved_amount):
			frappe.throw(_("Part of {0} is cleared or asked for already: cancel that first.").format(frappe.bold(self.name)), title=_("In Use"))
		cg.undo(self)

	def on_cancel(self):
		self.db_set({"status": "Cancelled", "outstanding_amount": 0, "active_key": None})
		cg.log(self, "CG Cancelled", self.original_amount)

	def on_discard(self):
		self.db_set({"status": "Cancelled", "active_key": None})

	@frappe.whitelist()
	def reverse(self, reason: str):
		cg_special.reverse_register(self, reason)
