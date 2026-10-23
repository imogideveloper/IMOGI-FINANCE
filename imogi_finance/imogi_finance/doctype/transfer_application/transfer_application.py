# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from imogi_finance import approval
from imogi_finance.transfer_application import allowed_references, bank_of, make_payment_entries, reference_details, settings


class TransferApplication(Document):
	"""A request to pay several beneficiaries by bank transfer (imogi_finance/transfer_application.py). Status: Draft
	-> Pending Approval, level by level by the Approval Setting's Transfer Application line -> Approved -> Partially
	Paid / Paid as its Payment Entries are submitted; Rejected; Cancelled."""

	def onload(self):
		self.set_onload("export", int(bool(settings().enable_export)))

	def validate(self):
		self.bank_account = self.bank_account or settings().default_bank_account
		if self.bank_account:
			self.paid_from = frappe.db.get_value("Bank Account", self.bank_account, "account")
		self.set_lines()
		self.total = flt(sum(flt(row.amount) for row in self.items), self.precision("total"))
		if self.docstatus == 0:
			self.status = "Draft"
			self.paid_amount = 0

	def set_lines(self):
		"""Each line: a document it may pay (the settings'), its party and bank filled in where empty, more than
		nothing to pay; a line with no document, only where the settings allow an advance. Its cost center the
		lines' documents' one when they share one."""
		allowed = allowed_references()
		centers = []
		for row in self.items:
			row.company = self.company
			if row.reference_doctype and row.reference_doctype not in allowed:
				frappe.throw(_("Row {0}: a line cannot pay a {1} (Transfer Application Settings).").format(row.idx, _(row.reference_doctype)))
			if row.reference_doctype and row.reference_name:
				details = reference_details(row.reference_doctype, row.reference_name)
				row.party_type, row.party = details["party_type"], details["party"]
				for field in ("party_name", "description", "bank", "account_no", "account_holder", "bank_branch"):
					row.set(field, row.get(field) or details.get(field))
				if self.docstatus == 0 and flt(row.amount) - flt(details["amount"]) > 0.005:
					frappe.throw(
						_("Row {0}: {1} has {2} left to pay.").format(row.idx, frappe.bold(row.reference_name), frappe.format(details["amount"], {"fieldtype": "Currency"})),
						title=_("More Than Outstanding"),
					)
				centers.append(details.get("cost_center"))
			elif not settings().allow_no_reference:
				frappe.throw(_("Row {0}: choose the document it pays (lines without one are off in Transfer Application Settings).").format(row.idx))
			elif row.party:
				for field, value in bank_of(row.party_type, row.party).items():
					row.set(field, row.get(field) or value)
			if flt(row.amount) <= 0:
				frappe.throw(_("Row {0}: the amount must be more than 0.").format(row.idx))
		if not self.cost_center and centers:
			self.cost_center = approval.common_cost_center(filter(None, centers))

	def before_submit(self):
		missing = [str(row.idx) for row in self.items if not (row.bank and row.account_no)]
		if missing:
			frappe.throw(_("Rows {0}: set the bank and account number to transfer to (or on the party: Bank Details).").format(", ".join(missing)), title=_("Bank Details Missing"))
		approval.start_single(self, approval.TRANSFER, self.total, self.cost_center)

	def before_cancel(self):
		paid = frappe.get_all("Payment Entry", {"transfer_application": self.name, "docstatus": 1}, pluck="name")
		if paid:
			frappe.throw(_("{0} has submitted payments ({1}): cancel them first.").format(self.name, ", ".join(paid)), title=_("Already Paid"))

	def on_cancel(self):
		approval.close_all(self)
		self.db_set("status", "Cancelled")

	@frappe.whitelist()
	def approve(self):
		approval.approve(self)

	@frappe.whitelist()
	def reject(self, reason: str):
		approval.reject(self, reason)

	@frappe.whitelist()
	def create_payment_entries(self):
		frappe.only_for(("Accounts Manager", "Accounts User", "System Manager"))
		if self.docstatus != 1 or self.status not in ("Approved", "Partially Paid"):
			frappe.throw(_("Only an approved Transfer Application is paid."))
		return make_payment_entries(self)
