# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, get_last_day, getdate

from imogi_finance import accrual
from imogi_finance.imogi_finance.doctype.accrual_type.accrual_type import check_accounts


class AccrualRegister(Document):
	"""An estimated expense booked before its bill: what it is (type, cost center, service reference and month), its amount and
	what is left of it (accrual.py). Submitted, a new one is booked by a Journal Entry of its own; one posted before is
	registered from that journal's expense line, and no journal is made.

	Status: Draft -> Open -> Partially Settled -> Cleared / Released / Closed (both) -> or Cancelled."""

	@property
	def reserved_amount(self):
		return accrual.reserved_of(self.name) if self.docstatus == 1 else 0

	def validate(self):
		accrual.check_enabled(self.company)
		kind = frappe.get_cached_doc("Accrual Type", self.accrual_type)
		if kind.company != self.company or not kind.enabled:
			frappe.throw(_("Accrual Type {0} is not one of {1}, or is disabled.").format(frappe.bold(kind.type_name), frappe.bold(self.company)))
		self.accrued_account = self.accrued_account or kind.accrued_account
		self.supplier = self.supplier or kind.default_supplier
		self.service_reference = (self.service_reference or "").strip()
		self.set_service_period()
		if self.method == accrual.EXISTING:
			self.take_journal_line()
		else:
			self.cost_center = self.cost_center or accrual.cost_center_of(self.branch)
			# (an amended or duplicated one: its journal is made anew)
			self.journal_entry = self.journal_entry_row = None
			self.expense_account = self.expense_account or kind.expense_account
		check_accounts(self.company, self.expense_account, self.accrued_account)
		if flt(self.amount) <= 0:
			frappe.throw(_("The accrual's amount must be above zero."))
		if kind.service_reference_required and not self.service_reference:
			frappe.throw(_("Give its Service Reference (customer or meter number)."), frappe.MandatoryError)
		if kind.service_period_required and not self.service_period:
			frappe.throw(_("Give its Service From and Service To: when {0} was used.").format(frappe.bold(kind.type_name)), frappe.MandatoryError)
		if kind.supplier_required and not self.supplier:
			frappe.throw(_("Give its Supplier: {0} is told apart by it.").format(frappe.bold(kind.type_name)), frappe.MandatoryError)
		self.check_cost_center()
		self.service_name = (self.service_name or "").strip() or f"{kind.type_name} {self.branch or frappe.get_cached_value('Cost Center', self.cost_center, 'cost_center_name')}"
		if self.service_period and self.service_period > getdate(self.posting_date):
			frappe.throw(_("The service month is after the posting date: only what was used is accrued."), title=_("Service Period"))
		self.check_same()
		self.outstanding_accrual = 0
		self.status = "Draft"

	def set_service_period(self):
		"""When it was used, from a day to a day; the month it ended in is what a bill is matched by. Given by its month only (the
		Excel file): the whole of that month."""
		before = self.get_doc_before_save()
		cleared = before and (before.service_from or before.service_to)
		if not (self.service_from or self.service_to) and self.service_period and not cleared:
			self.service_from = accrual.month(self.service_period)
		if self.service_from and not self.service_to:
			self.service_to = get_last_day(self.service_from)
		elif self.service_to and not self.service_from:
			self.service_from = accrual.month(self.service_to)
		if self.service_from and getdate(self.service_from) > getdate(self.service_to):
			frappe.throw(_("Service To is before Service From."), title=_("Service Period"))
		self.service_period = accrual.month(self.service_to)

	def take_journal_line(self):
		line = accrual.journal_line(self.journal_entry, self.journal_entry_row, self.accrued_account, self.name)
		if line.company != self.company:
			frappe.throw(_("Journal Entry {0} is another company's.").format(frappe.bold(self.journal_entry)))
		self.posting_date = line.posting_date
		self.expense_account = line.account
		self.cost_center = line.cost_center
		self.project = line.project
		self.amount = flt(self.amount) or line.amount
		# (less: part of it was settled before it was registered)
		if flt(self.amount - line.amount, 2) > 0:
			frappe.throw(
				_("The journal's line has {0} to register at most.").format(frappe.bold(frappe.format_value(line.amount, {"fieldtype": "Currency"}))),
				title=_("Above the Journal"),
			)

	def check_cost_center(self):
		found = frappe.db.get_value("Cost Center", self.cost_center, ["company", "is_group"], as_dict=True)
		if not found or found.company != self.company or found.is_group:
			frappe.throw(_("{0} is not a cost center of {1} (a group: choose one under it).").format(frappe.bold(self.cost_center), frappe.bold(self.company)))
		# (the cost center decides: it is what a bill is matched by)
		self.branch = accrual.branch_of(self.cost_center) or self.branch

	def check_same(self):
		"""Another accrual of the same thing and month: only with a reason (an estimate added to), else it is booked twice. Without
		a month: another one still open."""
		if self.duplicate_reason:
			return
		same = frappe.get_all(
			"Accrual Register",
			{
				"accrual_type": self.accrual_type,
				"cost_center": self.cost_center,
				"service_reference": self.service_reference,
				**({"service_period": self.service_period} if self.service_period else {"service_period": ["is", "not set"], "outstanding_accrual": [">", 0]}),
				"docstatus": 1,
				"name": ["!=", self.name],
			},
			pluck="name",
		)
		if same:
			frappe.throw(
				_("The same service and month is accrued already: {0}. If this one is meant to add to it, give the Reason for a Second Accrual (More Information).").format(
					", ".join(frappe.bold(name) for name in same)
				),
				title=_("Accrued Already"),
			)

	def describe(self):
		parts = [frappe.get_cached_value("Accrual Type", self.accrual_type, "type_name"), self.service_reference, self.service_period and getdate(self.service_period).strftime("%m/%Y")]
		return _("Accrual {0}: {1}").format(self.name, ", ".join(p for p in parts if p))

	def on_submit(self):
		if self.method == accrual.NEW:
			journal = accrual.make_journal(self)
			self.db_set({"journal_entry": journal.name, "journal_entry_row": journal.accounts[0].name})
		accrual.refresh_balance(self.name)
		self.reload()

	def before_cancel(self):
		used = frappe.get_all(
			"Accrual Allocation", {"accrual_register": self.name, "status": ["in", ["Reserved", "Active"]], "allocation_type": ["!=", "Adjustment"]}, pluck="reference_name"
		)
		if used:
			frappe.throw(_("Cancel what settles it first: {0}.").format(", ".join(sorted({u or "-" for u in used}))), title=_("In Use"))
		# its adjustments' journals, and its own, go with it; one registered from stays as it was
		for name in frappe.get_all("Accrual Allocation", {"accrual_register": self.name, "status": "Active"}, pluck="journal_entry"):
			frappe.get_doc("Journal Entry", name).cancel()
		if self.method == accrual.NEW and frappe.db.get_value("Journal Entry", self.journal_entry, "docstatus") == 1:
			journal = frappe.get_doc("Journal Entry", self.journal_entry)
			journal.flags.ignore_links = True
			journal.cancel()

	def on_cancel(self):
		accrual.refresh_balance(self.name)
		self.reload()
