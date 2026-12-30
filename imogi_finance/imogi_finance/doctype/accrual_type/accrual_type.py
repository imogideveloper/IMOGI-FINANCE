# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class AccrualType(Document):
	"""A kind of estimated expense (Electricity, Water...) of a company: its accounts and what its accruals are told apart by.
	Several kinds may share the same accounts: the kind is not the account."""

	def autoname(self):
		self.name = f"{self.type_name.strip()} - {frappe.get_cached_value('Company', self.company, 'abbr')}"

	def validate(self):
		check_accounts(self.company, self.expense_account, self.accrued_account)


def check_accounts(company, expense_account, accrued_account):
	for account, root_type in ((expense_account, "Expense"), (accrued_account, "Liability")):
		found = frappe.db.get_value("Account", account, ["company", "is_group", "root_type", "account_type"], as_dict=True)
		if not found or found.company != company or found.is_group or found.root_type != root_type:
			frappe.throw(
				_("{0} is not {1} account of {2} (a group: choose one under it).").format(
					frappe.bold(account), _("an expense") if root_type == "Expense" else _("a liability"), frappe.bold(company)
				),
				title=_("Another Account"),
			)
		# (a payable is a supplier's, by invoice: its journal lines need a party)
		if found.account_type == "Payable":
			frappe.throw(
				_("{0} is a supplier payable: accruals need an accrued expense account.").format(frappe.bold(account)), title=_("Another Account")
			)
