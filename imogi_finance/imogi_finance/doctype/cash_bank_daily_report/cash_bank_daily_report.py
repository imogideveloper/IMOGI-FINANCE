# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.desk.form.assign_to import _add as assign_to, set_status
from frappe.model.document import Document
from frappe.utils import flt, formatdate, getdate, now_datetime, today

from imogi_finance import cash_bank


class CashBankDailyReport(Document):
	"""A cash / bank account's day, from the ledger: its opening balance, the vouchers in and out (from / to whom,
	remark, the running balance) and its closing; one per account and day. Submitted, the day is closed (no voucher
	on the account is posted or cancelled on it: cash_bank.check_closed_day) and goes to its approver (Cash Bank
	Settings: who approves, who acknowledges each account), who closes it; days with vouchers are closed in turn,
	none skipped. Its print: the day as it was, signed by who prepared, approved and acknowledged it.

	Only what is booked is in it; printed once closed.

	Status: Draft -> Pending Approval (an approver is set) -> Closed; Cancelled (the day reopened)."""

	def validate(self):
		company, account_type, is_group = frappe.get_cached_value("Account", self.account, ["company", "account_type", "is_group"])
		if company != self.company or is_group or account_type not in ("Bank", "Cash"):
			frappe.throw(_("{0} is not a cash or bank account of {1}.").format(frappe.bold(self.account), frappe.bold(self.company)))
		if getdate(self.report_date) > getdate(today()):
			frappe.throw(_("{0} has not come yet: a day is reported once it is here.").format(formatdate(self.report_date)))
		other = frappe.db.get_value(
			"Cash Bank Daily Report",
			{"account": self.account, "report_date": self.report_date, "docstatus": ["<", 2], "name": ["!=", self.name]},
			"name",
		)
		if other:
			frappe.throw(_("{0} of {1} has its report already: {2}.").format(formatdate(self.report_date), frappe.bold(self.account), frappe.bold(other)), title=_("Reported Already"))
		signer = next((row for row in frappe.get_single("Cash Bank Settings").signers if row.account == self.account), None)
		self.approver = signer.approver if signer else None
		self.acknowledger = signer.acknowledger if signer else None
		if self.docstatus == 0:
			self.refresh_day()
			self.status = "Draft"

	def refresh_day(self):
		"""The day from the ledger, as it is now."""
		self.opening_balance = cash_bank.opening(self.company, self.account, self.report_date)
		balance = flt(self.opening_balance)
		self.set("lines", [])
		for row in cash_bank.day_lines(self.company, self.account, self.report_date):
			balance += flt(row.inflow) - flt(row.outflow)
			self.append(
				"lines",
				{
					"voucher_type": row.voucher_type,
					"voucher_no": row.voucher_no,
					"party": (row.party or "")[:140],
					"remark": (row.remark or "")[:140],
					"inflow": row.inflow,
					"outflow": row.outflow,
					"balance": balance,
				},
			)
		self.inflow = sum(flt(row.inflow) for row in self.lines)
		self.outflow = sum(flt(row.outflow) for row in self.lines)
		self.closing_balance = flt(self.opening_balance) + flt(self.inflow) - flt(self.outflow)

	def before_submit(self):
		self.refresh_day()
		self.check_no_day_skipped()
		self.status = "Pending Approval" if self.approver else "Closed"
		if not self.approver:
			self.approved_on = now_datetime()

	def check_no_day_skipped(self):
		"""Since the account's last closed day, every day with vouchers closed before this one."""
		last = frappe.db.sql(
			"""select max(report_date) from `tabCash Bank Daily Report`
			where account = %s and docstatus = 1 and report_date < %s""",
			(self.account, self.report_date),
		)[0][0]
		if not last:
			return
		skipped = frappe.db.sql_list(
			"""select distinct posting_date from `tabGL Entry`
			where company = %s and account = %s and is_cancelled = 0 and posting_date > %s and posting_date < %s
			order by posting_date""",
			(self.company, self.account, last, self.report_date),
		)
		if skipped:
			days = ", ".join(formatdate(day) for day in skipped[:5]) + (" …" if len(skipped) > 5 else "")
			frappe.throw(
				_("Close the days before it first ({0} has vouchers on {1}, not closed yet).").format(frappe.bold(self.account), days),
				title=_("Days Not Closed"),
			)

	def on_submit(self):
		if self.status == "Pending Approval":
			self.share_with_approver()
			assign_to(
				{"assign_to": [self.approver], "doctype": self.doctype, "name": self.name, "notify": 1,
					"description": _("Approve the {0} report of {1}").format(formatdate(self.report_date), self.account)},
				ignore_permissions=True,
			)

	def share_with_approver(self):
		"""Its approver (Cash Bank Settings: anyone, not only the accounts team) opens, approves and prints it."""
		frappe.share.add_docshare(self.doctype, self.name, self.approver, read=1, notify=0, flags={"ignore_share_permission": True})
		# (the desk knows the doctype as theirs from their next boot: their cached one dropped)
		frappe.clear_cache(user=self.approver)

	@frappe.whitelist()
	def approve(self):
		if self.docstatus != 1 or self.status != "Pending Approval":
			frappe.throw(_("{0} is not waiting for approval.").format(self.name))
		if frappe.session.user != self.approver:
			frappe.throw(_("{0} is approved by {1}.").format(self.name, frappe.bold(self.approver)), frappe.PermissionError, title=_("Not Your Approval"))
		self.db_set({"status": "Closed", "approved_on": now_datetime()})
		self.close_task()
		self.add_comment("Info", _("Approved: the day is closed"))
		self.notify_update()

	def before_print(self, settings=None):
		"""Printed once closed (approved): the day as it was booked and signed, not a draft or one waiting."""
		if self.status != "Closed":
			frappe.throw(
				_("{0} is printed once it is closed (approved): it is {1}.").format(self.name, _(self.status).lower()),
				frappe.PermissionError,
				title=_("Not Closed Yet"),
			)

	def on_cancel(self):
		self.close_task()
		self.db_set("status", "Cancelled")

	def close_task(self):
		if self.approver and frappe.db.exists("ToDo", {"reference_type": self.doctype, "reference_name": self.name, "allocated_to": self.approver, "status": "Open"}):
			set_status(self.doctype, self.name, assign_to=self.approver, status="Closed", ignore_permissions=True)
