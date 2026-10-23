# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import json

import frappe
from frappe import _
from frappe.desk.form.assign_to import _add as assign_to, set_status
from frappe.model.document import Document
from frappe.utils import flt, now_datetime

from imogi_finance import approval, budget_control

# who posts its journal by hand (when it could not be posted on its last approval)
POSTING_ROLES = ("Accounts Manager", "Accounts User", "System Manager")


class InternalCharge(Document):
	"""A cost one cost center paid charged to the ones that bear it (shared rent, power, head-office staff, software):
	each line a cost center charged, its account and share (an amount, or a percentage of the Amount to Charge).

	Approved line by line, in parallel: each by the approvers of the cost center it charges (the Approval Setting's
	Expense Request rule for its account and amount, up the cost center tree), level by level; an approver approves
	all their lines at once. When every line is approved, its Journal Entry is posted: the expense out of the cost
	center that paid it, into each one charged (the money moves nowhere). A line rejected rejects it (cancel and
	amend to ask again). Cancelled: its journal with it.

	Status: Draft -> Pending Approval -> Posted (Approved: its journal could not be posted yet) / Rejected -> Cancelled."""

	def validate(self):
		if self.allocation_basis == "Percentage":
			self.set_shares()
		for row in self.lines:
			row.expense_account = row.expense_account or self.expense_account
			if not row.expense_account:
				frappe.throw(_("Row {0}: choose its expense account (or the charge's).").format(row.idx), frappe.MandatoryError)
			if flt(row.amount) <= 0:
				frappe.throw(_("Row {0}: the amount must be above zero.").format(row.idx))
			if row.target_cost_center == self.source_cost_center:
				frappe.throw(_("Row {0}: {1} is the cost center that paid it: charge another one.").format(row.idx, frappe.bold(row.target_cost_center)))
			account = frappe.db.get_value("Account", row.expense_account, ["company", "is_group", "root_type"], as_dict=True)
			if not account or account.company != self.company or account.is_group or account.root_type != "Expense":
				frappe.throw(_("Row {0}: {1} is not an expense account of {2}.").format(row.idx, frappe.bold(row.expense_account), frappe.bold(self.company)))
			for cost_center in (row.target_cost_center, self.source_cost_center):
				company, is_group = frappe.get_cached_value("Cost Center", cost_center, ["company", "is_group"])
				if company != self.company or is_group:
					frappe.throw(_("{0} is not a cost center of {1} (a group: choose one under it).").format(frappe.bold(cost_center), frappe.bold(self.company)))
		self.total = flt(sum(flt(row.amount) for row in self.lines), self.precision("total"))
		if self.docstatus == 0:
			self.status = "Draft"

	def set_shares(self):
		"""Each line's amount, its percentage of the Amount to Charge (the last the rest); the percentages 100."""
		percent = sum(flt(row.percentage) for row in self.lines)
		if abs(percent - 100) > 0.001:
			frappe.throw(_("The percentages add up to {0}%: they must make 100%.").format(flt(percent, 2)), title=_("Not 100%"))
		left = flt(self.total_to_charge)
		for index, row in enumerate(self.lines):
			row.amount = left if index == len(self.lines) - 1 else flt(flt(self.total_to_charge) * flt(row.percentage) / 100, row.precision("amount"))
			left = flt(left - row.amount, row.precision("amount"))

	def before_submit(self):
		# within each charged cost center's budget (as an Expense Request's lines)
		budget_control.check(self)
		for row in self.lines:
			setting = approval.get_setting(row.target_cost_center, approval.EXPENSE)
			if not setting:
				frappe.throw(
					_("No active Approval Setting with Expense Request rules for {0} or a group above it: its approvers agree to the charge.").format(
						frappe.bold(row.target_cost_center)
					),
					title=_("No Approval Setting"),
				)
			route = approval.route_for(setting, [row.expense_account], flt(row.amount))
			row.route = json.dumps({str(level): user for level, user in route.items()})
			row.current_level = min(route) if route else 0
			row.approver = route.get(row.current_level)
			row.line_status = "Pending" if route else "Approved"
			row.approved_on = None if route else now_datetime()
		self.status = "Pending Approval" if any(row.line_status == "Pending" for row in self.lines) else "Approved"

	def on_submit(self):
		for user in {row.approver for row in self.lines if row.line_status == "Pending"}:
			self.ask(user)
		if self.status == "Approved":
			self.post_quietly()

	def before_cancel(self):
		if self.journal_entry and frappe.db.get_value("Journal Entry", self.journal_entry, "docstatus") == 1:
			journal = frappe.get_doc("Journal Entry", self.journal_entry)
			journal.flags.ignore_permissions = True
			journal.flags.ignore_links = True
			journal.flags.from_internal_charge = True
			journal.cancel()

	def on_cancel(self):
		for user in {row.approver for row in self.lines if row.approver}:
			self.done(user)
		self.db_set("status", "Cancelled")

	# approval, line by line

	def mine(self):
		if self.docstatus != 1 or self.status != "Pending Approval":
			frappe.throw(_("{0} is not waiting for approval.").format(self.name))
		lines = [row for row in self.lines if row.line_status == "Pending" and row.approver == frappe.session.user]
		if not lines:
			waiting = ", ".join(sorted({frappe.utils.get_fullname(row.approver) for row in self.lines if row.line_status == "Pending"}))
			frappe.throw(_("No line of {0} waits for you (waiting for: {1}).").format(self.name, waiting), frappe.PermissionError, title=_("Not Your Approval"))
		return lines

	@frappe.whitelist()
	def approve(self):
		"""The user approves every line waiting for them: each on to its next approver, or approved."""
		user = frappe.session.user
		for row in self.mine():
			route = {int(level): approver for level, approver in json.loads(row.route or "{}").items()}
			following = [level for level in sorted(route) if level > row.current_level]
			values = {"current_level": following[0], "approver": route[following[0]]} if following else {
				"current_level": 0, "line_status": "Approved", "approved_on": now_datetime()}
			row.db_set(values, update_modified=False)
			self.add_comment("Info", _("{0}: approved (level {1})").format(row.target_cost_center, row.current_level if following else max(route)))
		self.done(user)
		for next_user in {row.approver for row in self.lines if row.line_status == "Pending"}:
			self.ask(next_user)
		if all(row.line_status == "Approved" for row in self.lines):
			self.db_set("status", "Approved")
			self.post_quietly()
		self.notify_update()

	@frappe.whitelist()
	def reject(self, reason: str):
		"""The user rejects their lines, with the reason: the charge rejected (cancel and amend to ask again)."""
		if not (reason or "").strip():
			frappe.throw(_("Give the reason of the rejection."))
		for row in self.mine():
			row.db_set({"line_status": "Rejected"}, update_modified=False)
		for user in {row.approver for row in self.lines if row.approver}:
			self.done(user)
		self.db_set({"status": "Rejected", "rejected_by": frappe.session.user, "rejected_on": now_datetime(), "rejection_reason": reason.strip()})
		self.add_comment("Info", _("Rejected: {0}").format(reason.strip()))
		self.notify_update()

	def ask(self, user):
		if user and not frappe.db.exists("ToDo", {"reference_type": self.doctype, "reference_name": self.name, "allocated_to": user, "status": "Open"}):
			assign_to(
				{"assign_to": [user], "doctype": self.doctype, "name": self.name, "notify": 1,
					"description": _("Agree to Internal Charge {0}: {1}").format(self.name, self.reason)},
				ignore_permissions=True,
			)

	def done(self, user):
		# (still the approver of another of its lines: their task stays)
		if any(row.line_status == "Pending" and row.approver == user for row in self.lines):
			return
		if frappe.db.exists("ToDo", {"reference_type": self.doctype, "reference_name": self.name, "allocated_to": user, "status": "Open"}):
			set_status(self.doctype, self.name, assign_to=user, status="Closed", ignore_permissions=True)

	# posting

	def post_quietly(self):
		"""Its journal on its last approval; one that cannot be posted (a locked month) left for finance (Post)."""
		try:
			self.make_journal()
		except Exception:
			frappe.db.rollback(save_point="internal_charge_post")
			frappe.log_error(title=_("Internal Charge {0} not posted").format(self.name))
			self.add_comment("Info", _("Approved: its journal could not be posted yet (finance posts it)."))

	@frappe.whitelist()
	def post(self):
		"""Finance posts an approved charge whose journal could not be posted on its last approval."""
		frappe.only_for(POSTING_ROLES)
		if self.docstatus != 1 or self.status != "Approved":
			frappe.throw(_("Only an approved charge without its journal is posted."))
		self.make_journal()
		self.notify_update()
		return self.journal_entry

	def make_journal(self):
		frappe.db.savepoint("internal_charge_post")
		journal = frappe.get_doc(
			{
				"doctype": "Journal Entry",
				"voucher_type": "Journal Entry",
				"company": self.company,
				"posting_date": self.posting_date,
				"user_remark": _("Internal Charge {0}: {1}").format(self.name, self.reason),
				"accounts": [],
			}
		)
		paid = {}
		for row in self.lines:
			paid[row.expense_account] = flt(paid.get(row.expense_account)) + flt(row.amount)
			journal.append("accounts", {"account": row.expense_account, "cost_center": row.target_cost_center, "debit_in_account_currency": flt(row.amount)})
		for account, amount in paid.items():
			journal.append("accounts", {"account": account, "cost_center": self.source_cost_center, "credit_in_account_currency": amount})
		journal.flags.ignore_permissions = True
		journal.insert()
		journal.submit()
		self.db_set({"journal_entry": journal.name, "posted_on": now_datetime(), "status": "Posted"})
		self.add_comment("Info", _("Posted: Journal Entry {0}").format(journal.name))


def journal_entry_cancelled(doc, method=None):
	"""A charge's journal cancelled on its own: the charge back to Approved, to post again."""
	name = frappe.db.get_value("Internal Charge", {"journal_entry": doc.name, "docstatus": 1}, "name")
	if name and not doc.flags.get("from_internal_charge"):
		frappe.db.set_value("Internal Charge", name, {"status": "Approved", "journal_entry": None, "posted_on": None})
