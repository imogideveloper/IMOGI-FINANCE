# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_months, flt, get_first_day, get_last_day, getdate

from imogi_finance.imogi_finance.doctype.tax_period_closing.tax_period_closing import MONTHS
from imogi_finance.imogi_finance.doctype.tax_profile.tax_profile import get_tax_profile


class TaxPaymentBatch(Document):
	"""A tax month's tax paid (setor pajak): its PPN Kurang Bayar (the month's Tax Period Closing) or the PPh
	withheld to one payable account in the month; less what was paid for it before (paid in parts, never
	twice); with its proof (Kode Billing, NTPN, the Bukti Penerimaan Negara) and its due date (PPh the 15th of the
	next month, PPN its last day). On submit the journal: the payable debited, the bank credited (the NTPN as its
	reference); cancelled with it."""

	def validate(self):
		self.status = "Draft"
		start = getdate(f"{self.year}-{MONTHS.index(self.month) + 1:02d}-01")
		self.from_date, self.to_date = get_first_day(start), get_last_day(start)
		next_month = add_months(start, 1)
		self.due_date = next_month.replace(day=15) if self.tax_type == "PPh" else get_last_day(next_month)
		self.set_owed()
		if not flt(self.amount):
			self.amount = max(flt(self.owed) - flt(self.paid_before), 0)
		self.validate_amount()
		self.validate_payment_account()

	def set_owed(self):
		"""What the month owes on this tax and what was paid for it before."""
		self.tax_period_closing = None
		if self.tax_type == "PPN":
			self.pph_account = None
			self.payable_account = get_tax_profile(self.company).ppn_payable_account
			closing = frappe.db.get_value(
				"Tax Period Closing",
				{"company": self.company, "month": self.month, "year": self.year, "docstatus": 1},
				["name", "ppn_payable"],
				as_dict=True,
			)
			self.tax_period_closing = closing.name if closing else None
			self.owed = flt(closing.ppn_payable) if closing else 0
		else:
			if self.pph_account not in pph_accounts(self.company):
				frappe.throw(
					_("{0} is not a PPh payable account of {1} (each Tax Withholding Category's).").format(
						frappe.bold(self.pph_account), frappe.bold(self.company)
					)
				)
			self.payable_account = self.pph_account
			self.owed = withheld(self.company, self.pph_account, self.from_date, self.to_date)
		self.paid_before = flt(
			frappe.db.sql(
				"""select sum(amount) from `tabTax Payment Batch`
				where company = %s and tax_type = %s and payable_account = %s and month = %s and year = %s
					and docstatus = 1 and name != %s""",
				(self.company, self.tax_type, self.payable_account, self.month, self.year, self.name or ""),
			)[0][0]
		)

	def validate_amount(self):
		if self.tax_type == "PPN" and not self.tax_period_closing:
			frappe.throw(
				_("{0} {1} is not closed yet: its PPN Kurang Bayar comes from its Tax Period Closing.").format(_(self.month), self.year),
				title=_("Month Not Closed"),
			)
		left = flt(self.owed) - flt(self.paid_before)
		if flt(self.amount) <= 0:
			frappe.throw(_("Nothing to pay: {0} {1} {2} owes {3}.").format(self.tax_type, _(self.month), self.year, self.money(left)), title=_("Nothing Owed"))
		if flt(self.amount) - left > 0.5:
			frappe.throw(
				_("{0} {1} {2} owes {3} (paid before: {4}): {5} is more.").format(
					self.tax_type, _(self.month), self.year, self.money(flt(self.owed)), self.money(flt(self.paid_before)), self.money(flt(self.amount))
				),
				title=_("More Than Owed"),
			)

	def validate_payment_account(self):
		company, account_type, is_group = frappe.get_cached_value("Account", self.payment_account, ["company", "account_type", "is_group"])
		if company != self.company or is_group or account_type not in ("Bank", "Cash"):
			frappe.throw(_("Paid From: {0} is not a bank or cash account of {1}.").format(frappe.bold(self.payment_account), frappe.bold(self.company)))

	def before_submit(self):
		if self.tax_type == "PPN" and not self.tax_period_closing:
			frappe.throw(
				_("{0} {1} is not closed yet: its PPN Kurang Bayar comes from its Tax Period Closing.").format(_(self.month), self.year),
				title=_("Month Not Closed"),
			)
		self.ntpn = (self.ntpn or "").strip().upper()
		if not re.fullmatch(r"[0-9A-Z]{16}", self.ntpn):
			frappe.throw(_("NTPN: the 16 characters on the bank's receipt (Bukti Penerimaan Negara)."), title=_("NTPN Needed"))

	def on_submit(self):
		journal = frappe.get_doc(
			{
				"doctype": "Journal Entry",
				"voucher_type": "Bank Entry",
				"company": self.company,
				"posting_date": self.payment_date,
				"cheque_no": self.ntpn,
				"cheque_date": self.payment_date,
				"user_remark": _("{0} {1} {2} paid, NTPN {3} ({4})").format(self.tax_type, _(self.month), self.year, self.ntpn, self.name),
				"accounts": [
					{"account": self.payable_account, "debit_in_account_currency": flt(self.amount)},
					{"account": self.payment_account, "credit_in_account_currency": flt(self.amount)},
				],
			}
		)
		journal.flags.ignore_permissions = True
		journal.insert()
		journal.submit()
		self.db_set({"journal_entry": journal.name, "status": "Paid"})

	def on_cancel(self):
		self.db_set("status", "Cancelled")
		if self.journal_entry and frappe.db.get_value("Journal Entry", self.journal_entry, "docstatus") == 1:
			journal = frappe.get_doc("Journal Entry", self.journal_entry)
			journal.flags.ignore_permissions = True
			journal.flags.ignore_links = True
			journal.cancel()

	def money(self, value):
		return frappe.format_value(value, {"fieldtype": "Currency", "options": frappe.get_cached_value("Company", self.company, "default_currency")})


def pph_accounts(company):
	"""The company's PPh payable accounts (on its Tax Withholding Categories)."""
	return frappe.get_all("Tax Withholding Account", {"company": company}, pluck="account", distinct=True)


def withheld(company, account, from_date, to_date):
	"""The PPh withheld to an account in a month (its payments left out)."""
	return flt(
		frappe.db.sql(
			"""select sum(credit - debit) from `tabGL Entry`
			where company = %s and account = %s and is_cancelled = 0 and posting_date between %s and %s
				and voucher_no not in (select journal_entry from `tabTax Payment Batch` where docstatus = 1 and ifnull(journal_entry, '') != '')""",
			(company, account, from_date, to_date),
		)[0][0]
	)


@frappe.whitelist()
def get_pph_accounts(company: str) -> list:
	frappe.has_permission("Tax Payment Batch", "read", throw=True)
	return pph_accounts(company)
