# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, get_first_day, now_datetime

from imogi_finance import accrual, approval, budget_control, cg_special

# who posts an approved voucher (makes its Journal Entry)
from imogi_finance.imogi_finance.doctype.payment_voucher_settings.payment_voucher_settings import posting_roles


class AdministrativePaymentVoucher(Document):
	"""Money paid out of, or received into, a bank / cash account without an invoice: bank charges, a tax payment,
	petty cash, a refund, bank interest ... Its lines are the accounts on the other side, each with its cost
	center (as an Expense Request's).

	Status: Draft -> (Pay) Pending Approval, level by level by the Approval Setting's Payment Voucher rules ->
	Approved; (Receive) Approved on submit -> Posted (finance posts it: its Journal Entry, bank against the
	lines) -> Cancelled (the Journal Entry with it). A rejected one is cancelled and amended to ask again."""

	def onload(self):
		# (who posts it: Payment Voucher Settings; the form's Post button for them)
		self.set_onload("posting_roles", list(posting_roles()))

	def validate(self):
		self.set_mode_of_payment()
		self.validate_accounts()
		self.set_deferral()
		# the lines paying what was accrued: their accruals
		accrual.prepare(self)
		self.total = flt(sum(flt(row.amount) for row in self.items), self.precision("total"))
		# the approvers' cost center: the one all the lines are under (as an Expense Request's)
		self.cost_center = approval.common_cost_center(row.cost_center for row in self.items)
		self.party_name = self.get_party_name()
		if self.docstatus == 0:
			self.status = "Draft"

	def set_mode_of_payment(self):
		"""Its mode of payment: Payment Voucher Settings' default when not given; required, if the settings say so."""
		conf = frappe.get_cached_doc("Payment Voucher Settings")
		if not self.mode_of_payment and conf.default_mode_of_payment:
			self.mode_of_payment = conf.default_mode_of_payment
		if conf.require_mode_of_payment and not self.mode_of_payment:
			frappe.throw(_("Choose its Mode of Payment."), title=_("Mode of Payment Required"))

	def validate_accounts(self):
		bank = frappe.db.get_value("Account", self.bank_account, ["account_type", "is_group", "company"], as_dict=True)
		if not bank or bank.is_group or bank.account_type not in ("Bank", "Cash") or bank.company != self.company:
			frappe.throw(_("Bank/Cash Account {0} must be a bank or cash account of {1}, not a group.").format(
				frappe.bold(self.bank_account), frappe.bold(self.company)))
		if not self.items:
			frappe.throw(_("Add at least one line."))
		for row in self.items:
			if flt(row.amount) <= 0:
				frappe.throw(_("Row {0}: the amount must be above zero.").format(row.idx))
			account = frappe.db.get_value("Account", row.account, ["is_group", "company", "account_type"], as_dict=True)
			if not account or account.is_group or account.company != self.company:
				frappe.throw(_("Row {0}: account {1} must be one of {2}, not a group.").format(row.idx, frappe.bold(row.account), frappe.bold(self.company)))
			if row.account == self.bank_account:
				frappe.throw(_("Row {0}: the line's account is the Bank/Cash Account itself.").format(row.idx))
			# a payable / receivable account is booked against a party
			if account.account_type in ("Payable", "Receivable") and not self.party:
				frappe.throw(_("Row {0}: account {1} needs a Party (set its Party Type and Party).").format(row.idx, frappe.bold(row.account)))
			if frappe.db.get_value("Cost Center", row.cost_center, "is_group"):
				frappe.throw(_("Row {0}: {1} is a group: choose one of its cost centers.").format(row.idx, frappe.bold(row.cost_center)))

	def set_deferral(self):
		"""Its deferred lines (paid now, expensed over months; a payment only): each its prepaid account from Deferred
		Expense Settings; the start and months of its Deferred Expense section (the first of the voucher's month and
		the first line's account's default when not given)."""
		from imogi_finance.imogi_finance.doctype.deferred_expense_settings.deferred_expense_settings import deferrable

		deferred = [row for row in self.items if row.is_deferred]
		for row in self.items:
			if not row.is_deferred:
				row.prepaid_account = None
		if not deferred:
			self.deferred_start_date, self.deferred_periods = None, 0
			return
		if self.direction != "Pay":
			frappe.throw(_("Only a payment's lines can be deferred."), title=_("Not Deferrable"))
		for row in deferred:
			deferral = deferrable(row.account)
			if not deferral:
				frappe.throw(
					_("Row {0}: {1} cannot be deferred: add it to Deferred Expense Settings (with its prepaid account) or untick Deferred.").format(
						row.idx, frappe.bold(row.account)
					),
					title=_("Not Deferrable"),
				)
			row.prepaid_account = deferral.prepaid_account
			if not cint(self.deferred_periods):
				self.deferred_periods = deferral.default_periods
		self.deferred_start_date = self.deferred_start_date or get_first_day(self.posting_date)

	def get_party_name(self):
		if not (self.party_type and self.party):
			return None
		field = {"Supplier": "supplier_name", "Customer": "customer_name", "Employee": "employee_name"}.get(self.party_type)
		return frappe.db.get_value(self.party_type, self.party, field) if field else self.party

	def before_submit(self):
		self.check_attachment()
		if self.direction == "Receive":
			# money in: no approval
			self.status = "Approved"
			self.current_level = 0
			return
		# (before the budget: a line settling an accrual counts by what is above it)
		accrual.reserve(self)
		# money out: within the lines' budgets (ERPNext's Budget: Stop refuses, Warn tells)
		budget_control.check(self)
		approval.start(self, [row.account for row in self.items], flt(self.total), approval.PAYMENT)

	def check_attachment(self):
		"""A reason that needs a supporting document: one attached (Frappe's attachments) before submitting."""
		if not frappe.db.get_value("Payment Voucher Reason", self.reason, "requires_attachment"):
			return
		if not frappe.db.exists("File", {"attached_to_doctype": self.doctype, "attached_to_name": self.name}):
			frappe.throw(
				_("Reason {0} needs a supporting document: attach it (paperclip in the sidebar) before submitting.").format(frappe.bold(self.reason)),
				title=_("Attachment Required"),
			)

	def before_cancel(self):
		# its deferred lines' months expensed go with it
		from imogi_finance.deferred_expense import cancel_voucher_months

		cancel_voucher_months(self.name)
		# the posted Journal Entry goes with it
		if self.journal_entry and frappe.db.get_value("Journal Entry", self.journal_entry, "docstatus") == 1:
			journal = frappe.get_doc("Journal Entry", self.journal_entry)
			journal.flags.from_payment_voucher = True
			# it links back to this voucher (still submitted): not a reason to refuse
			journal.flags.ignore_links = True
			journal.cancel()
			# (after the voucher's own journal, else the budget would refuse it)
			accrual.restore(self)

	def on_cancel(self):
		approval.close_all(self)
		accrual.drop_reservation(self)
		self.db_set("status", "Cancelled")

	@frappe.whitelist()
	def approve(self):
		approval.approve(self)

	@frappe.whitelist()
	def reject(self, reason: str):
		approval.reject(self, reason)
		accrual.drop_reservation(self)
		cg_special.voucher_rejected(self)

	@frappe.whitelist()
	def post(self, posting_date: str | None = None):
		"""Finance posts an approved voucher: its Journal Entry (Bank / Cash Entry), the bank against the lines,
		submitted; the voucher Posted."""
		if not set(posting_roles()) & set(frappe.get_roles()):
			frappe.throw(_("Only the accounts team posts payment vouchers."), frappe.PermissionError)
		if self.docstatus != 1 or self.status != "Approved":
			frappe.throw(_("Only an approved payment voucher is posted."))
		if posting_date:
			self.db_set("posting_date", posting_date)
		# the accruals its lines settle reversed first, so the budget is checked with them out of it
		accrual.clear(self)
		journal = self.make_journal_entry()
		journal.insert()
		journal.submit()
		self.db_set({"journal_entry": journal.name, "status": "Posted", "posted_by": frappe.session.user, "posted_on": now_datetime()})
		accrual.finalize(self, booked_by=journal.name)
		# (a refund of a Customer Guarantee: its clearing posted with it)
		cg_special.voucher_posted(self)
		self.add_comment("Info", _("Posted: Journal Entry {0}").format(journal.name))
		self.notify_update()
		return journal.name

	def make_journal_entry(self):
		pay = self.direction == "Pay"
		bank_type = frappe.db.get_value("Account", self.bank_account, "account_type")
		journal = frappe.new_doc("Journal Entry")
		journal.update(
			{
				"voucher_type": "Bank Entry" if bank_type == "Bank" else "Cash Entry",
				"company": self.company,
				"posting_date": self.posting_date,
				"mode_of_payment": self.mode_of_payment,
				# ERPNext asks a bank entry's reference: the voucher's
				"cheque_no": self.name,
				"cheque_date": self.posting_date,
				"user_remark": f"{self.reason}: {self.justification}",
				"administrative_payment_voucher": self.name,
			}
		)
		for row in self.items:
			account_type = frappe.db.get_value("Account", row.account, "account_type")
			party = {"party_type": self.party_type, "party": self.party} if account_type in ("Payable", "Receivable") else {}
			journal.append(
				"accounts",
				{
					# a deferred line to its prepaid account, expensed month by month (deferred_expense.book_voucher_months)
					"account": row.prepaid_account if row.is_deferred and pay else row.account,
					"cost_center": row.cost_center,
					"debit_in_account_currency": flt(row.amount) if pay else 0,
					"credit_in_account_currency": 0 if pay else flt(row.amount),
					"user_remark": row.description,
					**party,
				},
			)
		journal.append(
			"accounts",
			{
				"account": self.bank_account,
				"cost_center": self.cost_center if not frappe.db.get_value("Cost Center", self.cost_center, "is_group") else self.items[0].cost_center,
				"debit_in_account_currency": 0 if pay else flt(self.total),
				"credit_in_account_currency": flt(self.total) if pay else 0,
			},
		)
		return journal


def journal_entry_cancelled(doc, method=None):
	"""A voucher's Journal Entry cancelled on its own (not with the voucher): the voucher back to Approved, to post
	again."""
	voucher = doc.get("administrative_payment_voucher")
	if not voucher or doc.flags.get("from_payment_voucher"):
		return
	frappe.db.set_value("Administrative Payment Voucher", voucher, {"status": "Approved", "journal_entry": None})
	# what it settled outstanding again, still reserved for the voucher
	accrual.restore(frappe.get_doc("Administrative Payment Voucher", voucher))
	cg_special.voucher_unposted(frappe.get_doc("Administrative Payment Voucher", voucher))
