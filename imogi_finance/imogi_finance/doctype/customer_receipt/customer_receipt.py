# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from imogi_finance.customer_receipt import (
	branch_of,
	currency_of,
	description_of,
	outstanding_of,
	settings,
)


class CustomerReceipt(Document):
	"""A kuitansi tagihan (imogi_finance/customer_receipt.py): its invoices or orders, of its customer, company and one
	branch, each billed at most what is still to be paid on it; submitted, it is issued and its payments follow."""

	def validate(self):
		self.set_missing_values()
		self.check_items()
		self.set_branch()
		self.total_amount = sum(flt(row.amount) for row in self.items)
		if self.docstatus == 0:
			self.paid_amount = 0
			self.outstanding_amount = self.total_amount
			self.status = "Draft"
		self.set_stamp()

	def set_missing_values(self):
		self.company = self.company or frappe.defaults.get_user_default("Company") or frappe.defaults.get_global_default("company")
		for row in self.items:
			row.reference_doctype = self.bill_for
			row.company = self.company
			if row.reference_name and not row.reference_date:
				date_field = "posting_date" if row.reference_doctype == "Sales Invoice" else "transaction_date"
				row.reference_date = frappe.db.get_value(row.reference_doctype, row.reference_name, date_field)
			if row.reference_name and not row.description:
				row.description = description_of(row.reference_doctype, row.reference_name)

	def check_items(self):
		"""Each one submitted, of the receipt's customer and company, once, billed more than nothing and at most what is
		still to be paid on it."""
		seen = set()
		for row in self.items:
			if row.reference_name in seen:
				frappe.throw(_("Row {0}: {1} is on the receipt twice.").format(row.idx, frappe.bold(row.reference_name)))
			seen.add(row.reference_name)
			ref = frappe.db.get_value(row.reference_doctype, row.reference_name, ["docstatus", "customer", "company"], as_dict=True)
			if not ref or ref.docstatus != 1:
				frappe.throw(_("Row {0}: {1} is not a submitted {2}.").format(row.idx, frappe.bold(row.reference_name), _(row.reference_doctype)))
			if ref.customer != self.customer or ref.company != self.company:
				frappe.throw(_("Row {0}: {1} is not {2}'s, of {3}.").format(row.idx, frappe.bold(row.reference_name), self.customer_name or self.customer, self.company))
			row.outstanding_amount = outstanding_of(row.reference_doctype, row.reference_name)
			if flt(row.amount) <= 0:
				frappe.throw(_("Row {0}: the amount to collect on {1} must be more than 0.").format(row.idx, frappe.bold(row.reference_name)))
			if self.docstatus == 0 and flt(row.amount) - flt(row.outstanding_amount) > 0.005:
				frappe.throw(
					_("Row {0}: {1} has {2} still to be paid; the receipt bills {3}.").format(
						row.idx, frappe.bold(row.reference_name), frappe.format(row.outstanding_amount, {"fieldtype": "Currency", "options": currency_of(self)}),
						frappe.format(row.amount, {"fieldtype": "Currency", "options": currency_of(self)}),
					),
					title=_("More Than Outstanding"),
				)

	def set_branch(self):
		"""Its invoices' / orders' one branch (their cost centers', Customer Receipt Settings); two branches: refused."""
		branches = {}
		for row in self.items:
			for branch in branch_of(row.reference_doctype, row.reference_name):
				branches.setdefault(branch, []).append(row.reference_name)
		if len(branches) > 1:
			frappe.throw(
				_("A receipt is of one branch; these are of {0}: {1}.").format(
					len(branches), "; ".join(f"{branch}: {', '.join(names)}" for branch, names in branches.items())
				),
				title=_("Several Branches"),
			)
		# (none of them in a mapped group: the settings' default branch)
		self.branch = next(iter(branches), None) or self.branch or settings().default_branch

	def set_stamp(self):
		"""A materai when the total is above the settings' amount: its kind as the settings have it (physical or
		e-materai only), else as chosen (physical by default)."""
		conf = settings()
		self.stamp_required = int(flt(self.total_amount) > flt(conf.stamp_threshold or 5000000))
		if not self.stamp_required:
			self.stamp_type = ""
			return
		forced = {"Physical only": "Physical", "E-materai only": "E-materai"}.get(conf.stamp_mode)
		self.stamp_type = forced or self.stamp_type or "Physical"

	def on_submit(self):
		self.db_set({"status": "Issued", "paid_amount": 0, "outstanding_amount": self.total_amount})

	def before_cancel(self):
		paid = frappe.get_all("Payment Entry", {"customer_receipt": self.name, "docstatus": 1}, pluck="name")
		if paid:
			frappe.throw(_("{0} has payments ({1}): cancel them first.").format(self.name, ", ".join(paid)), title=_("Receipt Paid"))

	def on_cancel(self):
		self.db_set("status", "Cancelled")
