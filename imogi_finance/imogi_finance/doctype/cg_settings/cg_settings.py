# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class CGSettings(Document):
	"""Customer Guarantee of a company (customer_guarantee.py): on or off, the account money of an unknown sender waits on, who looks
	for its owner, and after how many days it is late."""

	def validate(self):
		self.check_allowed()
		if not self.cg_account:
			return
		account = frappe.db.get_value("Account", self.cg_account, ["company", "root_type", "account_type", "is_group", "disabled", "account_currency"], as_dict=True)
		if account.company != self.company or account.root_type != "Liability" or account.is_group or account.disabled:
			frappe.throw(_("CG Account {0} is not a liability account of {1} (a group or disabled one neither).").format(frappe.bold(self.cg_account), frappe.bold(self.company)))
		# (those ask for a customer or supplier, who is not known yet)
		if account.account_type in ("Payable", "Receivable"):
			frappe.throw(_("CG Account {0} is a {1} account: it asks for a party, and the sender is not known yet. Choose another.").format(frappe.bold(self.cg_account), _(account.account_type)))
		if account.account_currency != frappe.get_cached_value("Company", self.company, "default_currency"):
			frappe.throw(_("CG Account {0} is not in the company's currency.").format(frappe.bold(self.cg_account)))

	def check_allowed(self):
		"""Where an Other Receipt may go: accounts of this company that ask for no party and are no bank (those are a payment, a transfer)."""
		for row in self.allowed_accounts:
			account = frappe.db.get_value("Account", row.account, ["company", "account_type", "is_group", "disabled"], as_dict=True)
			if account.company != self.company or account.is_group or account.disabled or account.account_type in ("Payable", "Receivable", "Bank", "Cash") or row.account == self.cg_account:
				frappe.throw(_("Row {0}: {1} cannot take an Other Receipt. Choose an income or other account of {2}, not a bank, receivable or payable one.").format(row.idx, frappe.bold(row.account), frappe.bold(self.company)))
		if self.refund_reason and frappe.db.get_value("Payment Voucher Reason", self.refund_reason, "direction") == "Receive":
			frappe.throw(_("Refund Reason {0} is for money received.").format(frappe.bold(self.refund_reason)))
