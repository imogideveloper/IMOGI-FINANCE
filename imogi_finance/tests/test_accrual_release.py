"""Accrual Management, phase 3 (accrual.py): a Payment Voucher settling an accrual, the Accrual Release Request, aging. Inside a
transaction rolled back: run with nothing committed."""

import unittest
from unittest.mock import patch

import frappe
from frappe.utils import flt

from imogi_finance import accrual, approval, budget_control
from imogi_finance.imogi_finance.report.accrual_aging.accrual_aging import execute as aging
from imogi_finance.tests import test_accrual_clearing
from imogi_finance.tests.test_accrual import DATE

M = 1000000
VOUCHER = "Administrative Payment Voucher"


class TestAccrualRelease(test_accrual_clearing.TestAccrualClearing):
	def setUp(self):
		super().setUp()
		self.bank = frappe.db.get_value("Account", {"company": self.company, "account_type": "Cash", "is_group": 0, "disabled": 0})
		self.reason = frappe.get_doc({"doctype": "Payment Voucher Reason", "reason": "Test Power Bill", "direction": "Pay"}).insert(ignore_mandatory=True).name

		# (one approver, whatever the site's Approval Settings)
		def single(doc, applies_to, amount, cost_center=None):
			self.assertEqual(applies_to, approval.RELEASE)
			doc.update({"status": "Pending Approval", "current_level": 1, "level_1_user": "Administrator"})

		self.engine = approval.start_single
		asked = patch("imogi_finance.approval.start_single", single)
		asked.start()
		self.addCleanup(asked.stop)

	def voucher(self, *lines, submit=True, approve=True, **values):
		rows = [{"account": row.pop("expense_account"), **row} for row in map(dict, lines)]
		doc = frappe.get_doc(
			{"doctype": VOUCHER, "company": self.company, "direction": "Pay", "posting_date": DATE, "reason": self.reason, "justification": "test",
				"bank_account": self.bank, "cost_center": self.centers[0], "items": rows, **values}
		).insert(ignore_mandatory=True)  # fmt: skip
		if submit:
			doc.submit()
			if approve:
				doc.approve()
		return doc

	def releasing(self, register, amount, submit=True, approve=True, attach=True, **values):
		doc = frappe.get_doc(
			{"doctype": "Accrual Release Request", "accrual_register": register.name, "posting_date": DATE, "release_amount": amount,
				"reason": "No longer owed", "explanation": "confirmed by the supplier", **values}
		).insert()  # fmt: skip
		if attach:
			frappe.get_doc({"doctype": "File", "file_name": "proof.txt", "file_url": "https://example.com/proof.txt",
				"attached_to_doctype": doc.doctype, "attached_to_name": doc.name}).insert(ignore_permissions=True)  # fmt: skip
		if submit:
			doc.submit()
			if approve:
				doc.approve()
		return doc

	def status(self, doc):
		return frappe.db.get_value(doc.doctype, doc.name, "status")

	def held(self, doc):
		return sorted(frappe.get_all("Accrual Allocation", {"reference_name": doc.name}, pluck="status"))

	# ---- the voucher

	def test_voucher_reserves_then_settles(self):
		reg = self.register()
		doc = self.voucher(self.line(5350000), approve=False)
		self.assertEqual((self.held(doc), self.left(reg)), (["Reserved"], ("Open", 5 * M)))
		self.assertEqual(budget_control.lines_of(doc), {(self.expense[0], self.centers[0]): 350000})
		self.refused(lambda: self.voucher(self.line(5 * M)))
		doc.approve()
		doc.post()
		self.assertEqual((self.status(doc), self.left(reg)), ("Posted", ("Cleared", 0)))
		self.assertEqual((self.balance(self.expense[0]), self.balance(self.liability[0])), (5350000, 0))
		self.assertEqual(frappe.db.get_value("Journal Entry", doc.accrual_journal, "docstatus"), 1)
		return reg, doc

	def test_voucher_journal_cancelled_alone(self):
		reg, doc = self.test_voucher_reserves_then_settles()
		reversal = doc.accrual_journal
		frappe.get_doc("Journal Entry", doc.journal_entry).cancel()
		doc.reload()
		self.assertEqual((doc.status, doc.accrual_journal, self.left(reg)), ("Approved", None, ("Open", 5 * M)))
		self.assertEqual(frappe.db.get_value("Journal Entry", reversal, "docstatus"), 2)
		self.assertEqual((self.balance(self.expense[0]), self.held(doc)), (5 * M, ["Cancelled", "Reserved"]))
		# posted again
		doc.post()
		self.assertEqual((self.left(reg), self.balance(self.expense[0])), (("Cleared", 0), 5350000))

	def test_voucher_cancelled(self):
		reg, doc = self.test_voucher_reserves_then_settles()
		doc.reload()
		doc.cancel()
		self.assertEqual((self.left(reg), self.balance(self.expense[0]), self.balance(self.liability[0])), (("Open", 5 * M), 5 * M, -5 * M))
		self.assertEqual(self.held(doc), ["Cancelled", "Cancelled"])
		self.assertEqual(self.voucher(self.line(5 * M)).docstatus, 1)

	def test_voucher_rejected(self):
		self.register()
		doc = self.voucher(self.line(5 * M), approve=False)
		doc.reject("wrong")
		self.assertEqual(self.held(doc), ["Cancelled"])

	def test_voucher_on_the_liability_itself(self):
		reg = self.register()
		doc = self.voucher(
			self.line(3 * M, expense_account=self.liability[0]), {"expense_account": self.expense[0], "cost_center": self.centers[0], "amount": 200000}
		)
		doc.post()
		self.assertFalse(doc.accrual_journal)
		self.assertEqual((self.left(reg), self.balance(self.expense[0]), self.balance(self.liability[0])), (("Partially Settled", 2 * M), 5200000, -2 * M))
		self.assertEqual(
			frappe.db.get_value("Accrual Allocation", {"reference_name": doc.name, "status": "Active"}, ["allocation_type", "journal_entry"]),
			("Direct Clearing", doc.journal_entry),
		)
		over = self.voucher(self.line(3 * M, expense_account=self.liability[0]), submit=False)
		self.assertEqual(over.items[0].accrual_matching, "Review Required")
		self.refused(over.submit)
		doc.reload()
		doc.cancel()
		self.assertEqual((self.left(reg), self.balance(self.liability[0])), (("Open", 5 * M), -5 * M))

	def test_voucher_within_its_budget(self):
		self.budget(5500000)
		self.register()
		doc = self.voucher(self.line(5400000))
		doc.post()
		self.assertEqual((self.status(doc), self.balance(self.expense[0])), ("Posted", 5400000))

	def test_voucher_received_or_plain(self):
		self.register()
		money_in = self.voucher(self.line(5 * M), submit=False, direction="Receive")
		self.assertFalse(money_in.items[0].is_accrual)
		doc = self.voucher({"expense_account": self.expense[0], "cost_center": self.centers[0], "amount": M})
		doc.post()
		self.assertEqual((self.held(doc), doc.accrual_journal), ([], None))
		# the feature off: as any other
		frappe.db.set_value("Accrual Settings", self.company, "enabled", 0)
		frappe.clear_document_cache("Accrual Settings", self.company)
		off = self.voucher(self.line(5 * M))
		off.post()
		self.assertEqual((self.held(off), self.status(off)), ([], "Posted"))

	# ---- the release

	def test_released_once_approved(self):
		reg = self.register()
		doc = self.releasing(reg, 2 * M, approve=False)
		self.assertEqual((self.held(doc), self.left(reg)), (["Reserved"], ("Open", 5 * M)))
		doc.approve()
		self.assertEqual((self.held(doc), self.left(reg)), (["Active", "Used"], ("Partially Settled", 3 * M)))
		self.assertEqual((self.balance(self.expense[0]), self.balance(self.liability[0])), (3 * M, -3 * M))
		self.assertEqual(flt(frappe.db.get_value("Accrual Register", reg.name, "released_amount")), 2 * M)
		with self.assertRaises(frappe.LinkExistsError):
			frappe.get_doc("Journal Entry", doc.journal_entry).cancel()
		doc.reload()
		doc.cancel()
		self.assertEqual((self.status(doc), self.held(doc), self.left(reg)), ("Cancelled", ["Cancelled", "Cancelled"], ("Open", 5 * M)))
		self.assertEqual((self.balance(self.expense[0]), self.report()[0]["difference"]), (5 * M, 0))

	def test_release_needs_proof_and_reason(self):
		reg = self.register()
		self.refused(self.releasing(reg, M, submit=False, attach=False).submit, words="Attach")
		self.refused(lambda: self.releasing(reg, M, submit=False, reason=None), frappe.MandatoryError)
		self.refused(lambda: self.releasing(reg, 0, submit=False))
		self.refused(lambda: self.releasing(reg, M, submit=False, posting_date="2026-11-30"))

	def test_release_above_what_is_free(self):
		reg = self.register()
		self.refused(lambda: self.releasing(reg, 5 * M + 1, submit=False))
		waiting = self.releasing(reg, 2 * M, submit=False)
		request = self.request(self.line(4 * M, realization="Partial"))
		self.refused(waiting.submit, words="reserved")
		request.reload()
		request.cancel()
		waiting.reload()
		waiting.submit()
		# held by the release: no bill takes it
		self.assertEqual(self.request(self.line(4 * M), submit=False).items[0].accrual_amount, 3 * M)
		self.assertEqual(accrual.available_of(reg.name), 3 * M)
		waiting.reject("still owed")
		self.assertEqual(accrual.available_of(reg.name), 5 * M)

	def test_bill_after_the_release(self):
		reg = self.register()
		self.releasing(reg, 5 * M)
		self.assertEqual(self.left(reg), ("Released", 0))
		row = self.request(self.line(5 * M), submit=False).items[0]
		self.assertEqual((row.accrual_matching, row.accrual_register, row.accrual_amount), ("Released", reg.name, 0))
		bill = self.request(self.line(5 * M))
		self.assertEqual((self.held(bill), budget_control.lines_of(bill)), ([], {(self.expense[0], self.centers[0]): 5 * M}))
		before = frappe.db.count("Journal Entry")
		invoice = self.invoice(bill)
		self.assertEqual((frappe.db.count("Journal Entry"), self.balance(self.expense[0]), invoice.accrual_journal), (before, 5 * M, None))
		self.assertEqual((invoice.items[0].accrual_register, self.left(reg)), (reg.name, ("Released", 0)))
		invoice.cancel()
		self.assertEqual((self.balance(self.expense[0]), self.left(reg)), (0, ("Released", 0)))
		paid = self.voucher(self.line(M))
		paid.post()
		self.assertEqual((self.held(paid), paid.accrual_journal, self.balance(self.expense[0])), ([], None, M))
		# (the liability has nothing left to pay)
		self.refused(self.voucher(self.line(M, expense_account=self.liability[0]), submit=False).submit)

	def test_release_through_its_approval_setting(self):
		from imogi_finance import approval_center

		root = frappe.db.get_value("Cost Center", {"company": self.company, "is_group": 1, "parent_cost_center": ["in", ["", None]]})
		frappe.db.delete("Approval Line", {"applies_to": approval.RELEASE})
		reg = self.register()
		self.refused(lambda: self.real(self.releasing(reg, M, submit=False)).submit(), words="Accrual Release Request")
		name = frappe.db.get_value(approval.SETTING, {"cost_center": root})
		setting = frappe.get_doc(approval.SETTING, name) if name else frappe.get_doc({"doctype": approval.SETTING, "level": "National", "company": self.company})
		setting.is_active = 1
		setting.append("approval_lines", {"applies_to": approval.RELEASE, "level_1_user": "Administrator", "level_1_min_amount": 0})
		setting.flags.ignore_mandatory = True
		setting.save()
		self.assertIn("accrual releases", setting.rules_summary)
		doc = self.real(self.releasing(reg, M, submit=False)).submit()
		self.assertEqual((doc.status, doc.level_1_user), ("Pending Approval", "Administrator"))
		self.assertTrue(frappe.db.exists("ToDo", {"reference_type": doc.doctype, "reference_name": doc.name, "status": "Open"}))
		self.assertEqual(approval_center.act(doc.doctype, doc.name, "approve")["status"], "Approved")
		self.assertEqual(self.left(reg), ("Partially Settled", 4 * M))

	def real(self, doc):
		"""approved by the site's own engine, not the test's"""
		engine = patch("imogi_finance.approval.start_single", self.engine)
		engine.start()
		self.addCleanup(engine.stop)
		return doc

	def test_deferred_voucher_as_before(self):
		from imogi_finance.imogi_finance.doctype.deferred_expense_settings import deferred_expense_settings as deferral

		kept = patch.object(deferral, "deferrable", lambda account: frappe._dict(prepaid_account=self.liability[1], default_periods=3))
		kept.start()
		self.addCleanup(kept.stop)
		self.register()
		row = {"expense_account": self.expense[0], "cost_center": self.centers[0], "amount": 3 * M, "is_deferred": 1}
		doc = self.voucher(row)
		doc.post()
		self.assertEqual((self.balance(self.liability[1]), self.balance(self.expense[0]), doc.deferred_periods), (3 * M, 5 * M, 3))
		both = self.voucher(self.line(5 * M, is_deferred=1), submit=False)
		self.assertEqual(both.items[0].accrual_matching, "Review Required")
		self.refused(both.submit)

	def test_release_of_one_reversed_by_hand(self):
		from erpnext.accounts.doctype.journal_entry.journal_entry import make_reverse_journal_entry

		reg = self.register()
		journal = make_reverse_journal_entry(reg.journal_entry)
		journal.posting_date = DATE
		journal.insert()
		journal.submit()
		self.refused(lambda: self.releasing(reg, M, submit=False))

	# ---- aging

	def test_aging_as_it_was(self):
		def row(date, **filters):
			rows = aging({"company": self.company, "as_of_date": date, "accrual_type": self.kind.name, **filters})[1]
			return rows and [(r["days"], r["outstanding"]) for r in rows]

		reg = self.register(posting_date="2026-10-01", service_period="2026-09-01")
		self.assertEqual(row("2026-09-30"), [])
		self.assertEqual(row("2026-10-31"), [(30, 5 * M)])
		self.assertEqual(row("2026-11-01"), [(31, 5 * M)])
		self.assertEqual((row("2026-10-31", older_than="30"), row("2026-11-01", older_than="30")), ([], [(31, 5 * M)]))
		self.assertEqual(row("2026-10-31", based_on="Service Month"), [(31, 5 * M)])
		self.releasing(reg, 2 * M)
		self.assertEqual(row(DATE), [(89, 3 * M)])
		self.assertEqual(row("2026-12-31"), [(91, 3 * M)])
		cards = aging({"company": self.company, "as_of_date": "2026-12-31", "accrual_type": self.kind.name})[4]
		self.assertEqual([card["value"] for card in cards][:2] + [cards[3]["value"]], [1, 3 * M, 3 * M])
		self.assertEqual(row("2026-12-28"), [(88, 5 * M)])


def load_tests(loader, tests, pattern):
	# (the phases before it have their own files)
	names = [n for n in vars(TestAccrualRelease) if n.startswith("test_")]
	return unittest.TestSuite(TestAccrualRelease(n) for n in names)
