# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document

# each PPN account: its field, its root type, its name in Indonesian (as the chart of accounts names it)
PPN_ACCOUNTS = [
	("ppn_input_account", "Asset", "PPN Masukan"),
	("ppn_output_account", "Liability", "PPN Keluaran"),
	("ppn_payable_account", "Liability", "Hutang Pajak"),
]


class TaxProfile(Document):
	"""A company's tax accounts, for its tax registers, the month's Tax Period Closing (the PPN netting: the
	output against the input, the rest to the payable) and its tax payments. The PPh payable accounts are the
	Tax Withholding Categories' own (ERPNext keeps one per company on each): shown here, set there."""

	def validate(self):
		for fieldname, root_type, _name in PPN_ACCOUNTS:
			account = self.get(fieldname)
			company, is_group, actual = frappe.get_cached_value("Account", account, ["company", "is_group", "root_type"])
			label = _(self.meta.get_label(fieldname))
			if company != self.company:
				frappe.throw(_("{0}: {1} is not of {2}.").format(label, frappe.bold(account), frappe.bold(self.company)))
			if is_group:
				frappe.throw(_("{0}: {1} is a group account.").format(label, frappe.bold(account)))
			if actual != root_type:
				frappe.throw(
					_("{0}: {1} must be an account of type {2} (it is {3}).").format(label, frappe.bold(account), _(root_type), _(actual))
				)
		# (CoreTax: the seller's NPWP and NITKU, digits only)
		self.npwp = re.sub(r"\D", "", self.npwp or "")
		self.nitku = re.sub(r"\D", "", self.nitku or "")
		if self.npwp and len(self.npwp) != 16:
			frappe.throw(_("NPWP: 16 digits ({0} given).").format(len(self.npwp)))
		if self.nitku and len(self.nitku) != 22:
			frappe.throw(_("NITKU: 22 digits ({0} given).").format(len(self.nitku)))
		if self.ppn_output_account == self.ppn_payable_account:
			frappe.throw(_("The PPN Output and PPN Payable accounts must differ: the netting moves one into the other."))


def get_tax_profile(company, throw=True):
	"""A company's Tax Profile (cached)."""
	if frappe.db.exists("Tax Profile", company):
		return frappe.get_cached_doc("Tax Profile", company)
	if throw:
		frappe.throw(
			_("{0} has no Tax Profile yet: set its tax accounts first.").format(frappe.bold(company)), title=_("No Tax Profile")
		)


@frappe.whitelist()
def suggest_accounts(company: str) -> dict:
	"""For a new profile: the company's tax accounts named as Indonesian charts name them (PPN Masukan, PPN
	Keluaran, Hutang Pajak), a numbered one first."""
	frappe.has_permission("Tax Profile", "create", throw=True)
	suggested = {}
	for fieldname, root_type, name in PPN_ACCOUNTS:
		accounts = frappe.get_all(
			"Account",
			{"company": company, "is_group": 0, "disabled": 0, "root_type": root_type, "account_name": ["like", f"%{name}%"]},
			["name", "account_number"],
			order_by="account_number desc",
		)
		if accounts:
			suggested[fieldname] = accounts[0].name
	return suggested


@frappe.whitelist()
def get_pph_accounts(company: str) -> list:
	"""The Tax Withholding Categories and the company's payable account on each."""
	frappe.has_permission("Tax Profile", "read", throw=True)
	categories = frappe.get_all("Tax Withholding Category", pluck="name", order_by="name")
	accounts = dict(
		frappe.get_all(
			"Tax Withholding Account", {"company": company, "parent": ["in", categories or [""]]}, ["parent", "account"], as_list=True
		)
	)
	return [{"category": category, "account": accounts.get(category)} for category in categories]
