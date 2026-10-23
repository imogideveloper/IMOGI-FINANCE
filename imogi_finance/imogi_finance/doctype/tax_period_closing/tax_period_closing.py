# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, cint, flt, get_first_day, get_last_day, getdate, today

from imogi_finance import tax_register
from imogi_finance.imogi_finance.doctype.tax_profile.tax_profile import get_tax_profile

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]

# what the month's lock closes (ERPNext's Accounting Period): the documents that post tax
LOCKED_DOCTYPES = ["Purchase Invoice", "Sales Invoice", "Journal Entry"]


class TaxPeriodClosing(Document):
	"""A company's tax month closed (masa pajak PPN): its PPN Keluaran against its PPN Masukan (and the Masukan
	carried from before), from the ledger as the VAT registers have it; every invoice's tax invoice verified;
	on submit the netting journal (the Keluaran out, the Masukan used, the rest to PPN Kurang Bayar; a Masukan
	left over stays for the next month) and the month locked for the documents that post tax. Cancelled: the
	lock lifted, the journal cancelled (the last month closed first)."""

	def autoname(self):
		if self.amended_from:
			# (an amended closing, where Frappe leaves amendments to the doctype's naming: numbered after the
			# cancelled one, as Frappe numbers them)
			previous = frappe.db.get_value("Tax Period Closing", self.amended_from, "amended_from")
			prefix, number = (self.amended_from.rsplit("-", 1)[0], cint(self.amended_from.rsplit("-", 1)[1]) + 1) if previous else (self.amended_from, 1)
			self.name = f"{prefix}-{number}"
			return
		abbr = frappe.get_cached_value("Company", self.company, "abbr")
		self.name = f"TPC-{abbr}-{self.year}-{self.month_number():02d}"
		docstatus = frappe.db.get_value("Tax Period Closing", self.name, "docstatus")
		if docstatus is not None:
			frappe.throw(
				_("{0} {1} has a closing already: {2}.").format(_(self.month), self.year, frappe.bold(self.name))
				+ (" " + _("It is cancelled: amend it to close the month again.") if docstatus == 2 else ""),
				title=_("Closed Already"),
			)

	def month_number(self):
		return MONTHS.index(self.month) + 1

	def validate(self):
		start = getdate(f"{self.year}-{self.month_number():02d}-01")
		self.from_date, self.to_date = get_first_day(start), get_last_day(start)
		if not self.posting_date or not (self.from_date <= getdate(self.posting_date) <= self.to_date):
			self.posting_date = self.to_date
		other = frappe.db.get_value(
			"Tax Period Closing",
			{"company": self.company, "year": self.year, "month": self.month, "docstatus": ["<", 2], "name": ["!=", self.name]},
			"name",
		)
		if other:
			frappe.throw(_("{0} {1} has a closing already: {2}.").format(_(self.month), self.year, frappe.bold(other)), title=_("Closed Already"))
		self.refresh_totals()

	def refresh_totals(self):
		"""The month from the ledger, as of its last day (its netting journal itself left out)."""
		profile = get_tax_profile(self.company)
		exclude = [self.netting_journal] if self.netting_journal else []
		self.ppn_output = sum(row["ppn"] for row in tax_register.vat_rows(self.company, "Output", self.from_date, self.to_date))
		self.ppn_input = sum(row["ppn"] for row in tax_register.vat_rows(self.company, "Input", self.from_date, self.to_date))
		day_before = add_days(self.from_date, -1)
		self.ppn_output_before = -balance(self.company, profile.ppn_output_account, day_before, exclude)
		self.ppn_input_before = balance(self.company, profile.ppn_input_account, day_before, exclude)
		output = flt(self.ppn_output) + flt(self.ppn_output_before)
		available = flt(self.ppn_input) + flt(self.ppn_input_before)
		self.ppn_payable = max(output - available, 0)
		self.ppn_carry_forward = max(available - output, 0)
		self.pph_total = pph_withheld(self.company, self.from_date, self.to_date)
		rows = tax_register.vat_rows(self.company, "Input", self.from_date, self.to_date) + tax_register.vat_rows(
			self.company, "Output", self.from_date, self.to_date
		)
		totals = tax_register.summary(rows)
		self.invoices, self.verified, self.to_review = totals["invoices"], totals["verified"], totals["to_review"]

	def before_submit(self):
		if getdate(self.to_date) >= getdate(today()):
			frappe.throw(
				_("{0} {1} is not over yet: a month is closed once it has ended.").format(_(self.month), self.year), title=_("Too Early")
			)
		self.refresh_totals()
		if self.to_review:
			frappe.throw(
				_("{0} invoice(s) of the month have a tax invoice to review: verify them (VAT Input / Output Register, status To Review) before closing.").format(
					self.to_review
				),
				title=_("Tax Invoices to Review"),
			)

	def on_submit(self):
		self.db_set("netting_journal", self.make_netting_journal())
		if self.lock_month:
			self.db_set("accounting_period", self.lock())

	def make_netting_journal(self):
		"""Dr PPN Keluaran (all of it), Cr PPN Masukan (as much as there is, up to the Keluaran), Cr PPN Kurang
		Bayar (the rest). Nothing to net (no Keluaran): none, the Masukan carried forward."""
		output = flt(self.ppn_output) + flt(self.ppn_output_before)
		if output <= 0:
			return None
		profile = get_tax_profile(self.company)
		used = min(flt(self.ppn_input) + flt(self.ppn_input_before), output)
		accounts = [{"account": profile.ppn_output_account, "debit_in_account_currency": output}]
		if used:
			accounts.append({"account": profile.ppn_input_account, "credit_in_account_currency": used})
		if output - used:
			accounts.append({"account": profile.ppn_payable_account, "credit_in_account_currency": output - used})
		journal = frappe.get_doc(
			{
				"doctype": "Journal Entry",
				"voucher_type": "Journal Entry",
				"company": self.company,
				"posting_date": self.posting_date,
				"user_remark": _("PPN netting of {0} {1} ({2})").format(_(self.month), self.year, self.name),
				"accounts": accounts,
			}
		)
		journal.flags.ignore_permissions = True
		journal.insert()
		journal.submit()
		return journal.name

	def lock(self):
		"""The month closed (ERPNext's Accounting Period) for the documents that post tax; none when another
		period covers it already (told)."""
		overlap = frappe.db.get_value(
			"Accounting Period",
			{"company": self.company, "start_date": ["<=", self.to_date], "end_date": [">=", self.from_date]},
			"name",
		)
		if overlap:
			frappe.msgprint(_("Not locked: Accounting Period {0} covers the month already.").format(frappe.bold(overlap)), indicator="orange")
			return None
		period = frappe.get_doc(
			{
				"doctype": "Accounting Period",
				"period_name": _("Tax {0} {1}").format(self.month[:3], self.year),
				"company": self.company,
				"start_date": self.from_date,
				"end_date": self.to_date,
				"closed_documents": [{"document_type": doctype, "closed": 1} for doctype in LOCKED_DOCTYPES],
			}
		)
		period.flags.ignore_permissions = True
		period.insert()
		return period.name

	def on_cancel(self):
		later = frappe.db.sql(
			"""select name from `tabTax Period Closing` where company = %s and docstatus = 1 and from_date > %s limit 1""",
			(self.company, self.to_date),
		)
		if later:
			frappe.throw(_("{0} is closed after this month: cancel it first.").format(frappe.bold(later[0][0])), title=_("A Later Month Closed"))
		# the lock first (the journal's cancel posts in the month)
		period = self.accounting_period
		if period:
			# (unlinked first: a linked period cannot be deleted)
			self.db_set("accounting_period", None)
			if frappe.db.exists("Accounting Period", period):
				frappe.delete_doc("Accounting Period", period, ignore_permissions=True)
		if self.netting_journal and frappe.db.get_value("Journal Entry", self.netting_journal, "docstatus") == 1:
			journal = frappe.get_doc("Journal Entry", self.netting_journal)
			journal.flags.ignore_permissions = True
			journal.flags.ignore_links = True
			journal.cancel()


def balance(company, account, until, exclude=None):
	"""An account's balance (debit - credit) up to a day, some journals left out."""
	return flt(
		frappe.db.sql(
			"""select sum(debit - credit) from `tabGL Entry`
			where company = %s and account = %s and is_cancelled = 0 and posting_date <= %s and voucher_no not in %s""",
			(company, account, until, tuple(exclude or [""])),
		)[0][0]
	)


def pph_withheld(company, from_date, to_date):
	"""The PPh withheld in the month: credited to the Tax Withholding Categories' payable accounts."""
	accounts = frappe.get_all("Tax Withholding Account", {"company": company}, pluck="account", distinct=True)
	if not accounts:
		return 0
	return flt(
		frappe.db.sql(
			"""select sum(credit - debit) from `tabGL Entry`
			where company = %s and account in %s and is_cancelled = 0 and posting_date between %s and %s""",
			(company, tuple(accounts), from_date, to_date),
		)[0][0]
	)


@frappe.whitelist()
def get_review(name: str) -> list:
	"""For the form: the month's invoices whose tax invoice is not verified (both sides)."""
	doc = frappe.get_doc("Tax Period Closing", name)
	doc.check_permission("read")
	rows = []
	for side in ("Input", "Output"):
		for row in tax_register.vat_rows(doc.company, side, doc.from_date, doc.to_date):
			if row["status"] not in (tax_register.VERIFIED, tax_register.JOURNAL):
				rows.append({**row, "side": side})
	return rows
