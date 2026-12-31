"""Customer Guarantee, stage 3 (cg_special.py): other receipts, the company's own transfers and refunds, approved first; reversed on a
closed day, reminded of, and registered from a journal booked before. Everything inside a transaction rolled back: nothing committed."""

from unittest.mock import patch

import frappe
from frappe.utils import add_days, flt, getdate, today

from imogi_finance import approval, cg_special
from imogi_finance import customer_guarantee as cg
from imogi_finance.imogi_finance.report.cg_aging.cg_aging import execute as aging
from imogi_finance.tests import test_cg_clearing
from imogi_finance.tests.test_customer_guarantee import DATE, M

LATER = test_cg_clearing.LATER
VOUCHER = "Administrative Payment Voucher"


class TestCGSpecial(test_cg_clearing.TestCGClearing):
	def setUp(self):
		super().setUp()
		used = frappe.get_all("GL Entry", {"company": self.company}, pluck="account", distinct=True) or [""]
		self.income = frappe.db.get_value("Account", {"company": self.company, "root_type": "Income", "is_group": 0, "disabled": 0, "account_type": ["in", ["", "Income Account"]], "name": ["not in", used]})
		self.reason = frappe.get_doc({"doctype": "Payment Voucher Reason", "reason": "Test CG Refund", "direction": "Pay", "requires_attachment": 1}).insert().name
		self.settings.update({"refund_reason": self.reason, "allowed_accounts": [{"account": self.income}]}).save()
		root = frappe.db.get_value("Cost Center", {"company": self.company, "is_group": 1, "parent_cost_center": ["is", "not set"]})
		name = frappe.db.get_value("Approval Setting", {"cost_center": root, "is_active": 1})
		self.setting = frappe.get_doc("Approval Setting", name) if name else frappe.get_doc({"doctype": "Approval Setting", "level": "National", "company": self.company, "cost_center": root, "is_active": 1})
		lines = [row for row in self.setting.approval_lines if row.applies_to not in (approval.CG, approval.PAYMENT)]
		self.setting.set("approval_lines", lines)
		self.setting.append("approval_lines", {"applies_to": approval.CG, "level_1_user": "Administrator"})
		self.setting.append("approval_lines", {"applies_to": approval.PAYMENT, "all_accounts": 1, "level_1_user": "Administrator"})
		self.setting.save()
		mail = patch("imogi_finance.approval_email.notify_approver", lambda *a: None)
		mail.start()
		self.addCleanup(mail.stop)

	def special(self, register, kind, submit=True, approve=True, evidence="https://example.com/bukti-tes.pdf", **values):
		doc = frappe.get_doc(
			{"doctype": "CG Clearing", "cg_register": register.name, "clearing_type": kind, "posting_date": LATER, "reason": "alasan tes", "evidence": evidence, "clearing_amount": 10 * M, **values}
		).insert()
		if submit:
			doc.submit()
			if approve and doc.status == "Pending Approval":
				doc.approve()
				doc.reload()
		return doc

	def receipt(self, register, **values):
		return self.special(register, "Other Receipt", **{"target_account": self.income, **values})

	def held(self, register):
		return frappe.db.get_value("CG Register", register.name, ["status", "reserved_amount", "outstanding_amount"])

	def acts(self, register):
		return frappe.get_all("CG Activity", {"cg_register": register.name}, pluck="activity", order_by="name")

	def matched(self):
		"""the register agrees with the ledger, to the rupiah"""
		top = self.reconciled(add_days(today(), 1))[0]
		self.assertEqual(top["difference"], 0)

	# (setUp's other bank account, as one of the company's own)
	def origin(self):
		return frappe.get_doc({"doctype": "Bank Account", "account_name": "Test CG Origin", "bank": self.account.bank, "is_company_account": 1, "company": self.company, "account": self.__dict__.get("bank2") or self.second_bank()}).insert(ignore_mandatory=True)

	def second_bank(self):
		used = frappe.get_all("GL Entry", {"company": self.company}, pluck="account", distinct=True) or [""]
		return frappe.get_all("Account", {"company": self.company, "is_group": 0, "disabled": 0, "account_type": "Bank", "name": ["not in", [*used, self.ledger]]}, pluck="name", order_by="name")[0]

	def withdrawal(self, bank, amount=10 * M, date=DATE):
		return frappe.get_doc({"doctype": "Bank Transaction", "date": date, "bank_account": bank.name, "company": self.company, "currency": "IDR", "withdrawal": amount, "description": "PINDAH BUKU", "reference_number": "W1"}).insert().submit()

	def transfer(self, source, amount=10 * M):
		doc = frappe.get_doc({"doctype": "Payment Entry", "payment_type": "Internal Transfer", "company": self.company, "posting_date": DATE, "paid_from": source, "paid_to": self.ledger,
			"paid_amount": amount, "received_amount": amount, "source_exchange_rate": 1, "target_exchange_rate": 1, "reference_no": "T1", "reference_date": DATE,
			"cost_center": frappe.get_cached_value("Company", self.company, "cost_center")})  # fmt: skip
		doc.flags.ignore_mandatory = True
		return doc.insert().submit()

	# ---- other receipt

	def test_other_receipt(self):
		reg = self.register()
		doc = self.receipt(reg, approve=False, clearing_amount=3 * M)
		self.assertEqual((doc.status, self.held(reg), self.balance(self.liability)), ("Pending Approval", ("Open", 3 * M, 10 * M), -10 * M))
		self.assertTrue(frappe.db.exists("ToDo", {"reference_name": doc.name, "allocated_to": "Administrator", "status": "Open"}))
		self.refused(lambda: self.receipt(reg, clearing_amount=8 * M), "left")
		doc.approve()
		doc.reload()
		self.assertEqual((doc.status, self.held(reg)), ("Posted", ("Partially Cleared", 0, 7 * M)))
		self.assertEqual((self.balance(self.liability), self.balance(self.income)), (-7 * M, -3 * M))
		self.assertEqual(frappe.db.get_value("Journal Entry", doc.journal_entry, ["cg_clearing", "docstatus"]), (doc.name, 1))
		self.assertEqual(self.acts(reg), ["Received", "Requested", "Cleared"])
		self.matched()
		doc.cancel()
		self.assertEqual((self.held(reg), self.balance(self.income), self.balance(self.liability)), (("Open", 0, 10 * M), 0, -10 * M))
		self.matched()

	def test_other_receipt_refused(self):
		reg = self.register()
		self.refused(lambda: self.receipt(reg, target_account=self.expense), "Allowed Accounts")
		self.refused(lambda: self.receipt(reg, reason=" "), "Reason")
		self.refused(lambda: self.receipt(reg, evidence=None), "Evidence")
		self.refused(lambda: self.settings.append("allowed_accounts", {"account": self.ledger}) and self.settings.save(), "cannot take")

	def test_rejected_gives_it_back(self):
		reg = self.register()
		doc = self.receipt(reg, approve=False)
		doc.reject("bukan bunga")
		doc.reload()
		self.assertEqual((doc.status, self.held(reg), doc.journal_entry), ("Rejected", ("Open", 0, 10 * M), None))
		self.assertEqual(self.acts(reg)[-1], "Rejected")
		doc.cancel()
		self.assertEqual((self.held(reg), self.acts(reg)[-1]), (("Open", 0, 10 * M), "Rejected"))

	def test_cancelled_while_waiting(self):
		reg = self.register()
		doc = self.receipt(reg, approve=False)
		reg.reload()
		self.refused(reg.cancel, "cancel that first")
		doc.cancel()
		self.assertEqual(self.held(reg), ("Open", 0, 10 * M))
		self.assertFalse(frappe.db.exists("ToDo", {"reference_name": doc.name, "status": "Open"}))
		reg.reload()
		reg.cancel()

	def test_only_its_approver(self):
		reg = self.register()
		self.setting.approval_lines[-2].level_1_user = frappe.db.get_value("User", {"enabled": 1, "user_type": "System User", "name": ["!=", "Administrator"]})
		self.setting.save()
		doc = self.receipt(reg, approve=False)
		with self.assertRaises(frappe.PermissionError):
			doc.approve()
		self.assertEqual(self.held(reg)[1], 10 * M)

	def test_no_approver_for_its_amount(self):
		self.setting.approval_lines[-2].level_1_min_amount = 50 * M
		self.setting.save()
		reg = self.register()
		doc = self.receipt(reg)
		self.assertEqual((doc.status, self.held(reg)), ("Posted", ("Cleared", 0, 0)))
		self.assertEqual(self.acts(reg), ["Received", "Requested", "Cleared"])

	def test_no_approval_line(self):
		self.setting.set("approval_lines", [row for row in self.setting.approval_lines if row.applies_to != approval.CG])
		self.setting.save()
		reg = self.register()
		self.refused(lambda: self.receipt(reg), "CG Clearing")

	# ---- the company's own money

	def test_transfer_booked_already(self):
		source = self.second_bank()
		pay = self.transfer(source)
		reg = self.register(proceed_reason="ternyata dobel")
		self.assertEqual(self.balance(self.ledger), 20 * M)
		self.assertEqual([(r["name"], r["clearing_type"]) for r in cg.suggestions(reg) if r["clearing_type"] == "Internal Transfer"], [(pay.name, "Internal Transfer")])
		self.assertEqual(cg_special.values_for(reg.name, "Internal Transfer")["existing_transfer"], pay.name)
		doc = self.special(reg, "Internal Transfer", existing_transfer=pay.name, clearing_amount=1)
		self.assertEqual((doc.clearing_amount, doc.status, self.balance(self.ledger), self.balance(source), self.balance(self.liability)), (10 * M, "Posted", 10 * M, -10 * M, 0))
		self.assertEqual({str(frappe.db.get_value(d, n, "clearance_date")) for d, n in (("Payment Entry", pay.name), ("Journal Entry", doc.journal_entry))}, {DATE})
		self.matched()
		self.refused(lambda: self.special(self.register(self.transaction(reference_number="Z", description="Z"), proceed_reason="x"), "Internal Transfer", existing_transfer=pay.name), "already")
		doc.cancel()
		self.assertEqual((frappe.db.get_value("Payment Entry", pay.name, "clearance_date"), self.balance(self.ledger)), (None, 20 * M))

	def test_transfer_not_booked(self):
		bank = self.origin()
		out = self.withdrawal(bank)
		reg = self.register()
		row = next(r for r in cg.suggestions(reg) if r["name"] == out.name)
		self.assertEqual((row["strong"], row["clearing_type"]), (True, "Internal Transfer"))
		doc = self.special(reg, "Internal Transfer", transfer_out=out.name)
		self.assertEqual((self.balance(self.ledger), self.balance(bank.account), self.balance(self.liability)), (10 * M, -10 * M, 0))
		self.assertEqual(frappe.db.get_value("Bank Transaction", out.name, "status"), "Reconciled")
		self.matched()
		doc.cancel()
		self.assertEqual((frappe.db.get_value("Bank Transaction", out.name, "status"), self.balance(bank.account)), ("Unreconciled", 0))

	def test_transfer_refused(self):
		bank = self.origin()
		out, less = self.withdrawal(bank), self.withdrawal(bank, 9 * M)
		pay = self.transfer(bank.account)
		reg = self.register(proceed_reason="x")
		self.refused(lambda: self.special(reg, "Internal Transfer"), "Choose one")
		self.refused(lambda: self.special(reg, "Internal Transfer", transfer_out=out.name, existing_transfer=pay.name), "Choose one")
		self.refused(lambda: self.special(reg, "Internal Transfer", transfer_out=less.name), "money received")
		self.refused(lambda: self.special(reg, "Internal Transfer", transfer_out=reg.bank_transaction), "not money out")
		# (matched meanwhile, before it is approved)
		doc = self.special(reg, "Internal Transfer", approve=False, transfer_out=out.name)
		frappe.db.set_value("Bank Transaction", out.name, "unallocated_amount", 0)
		self.refused(doc.approve, "matched with a voucher")
		frappe.db.set_value("CG Register", reg.name, {"reserved_amount": 0, "cleared_amount": M})
		self.refused(lambda: self.special(reg, "Internal Transfer", transfer_out=out.name), "all of it")

	# ---- refund

	def refund(self, register, **values):
		return self.special(register, "Refund", **{"paid_from": self.second_bank(), "recipient_name": "Budi", "recipient_bank": "BCA", "recipient_account_no": "123456", "clearing_amount": 4 * M, **values})

	def test_refund(self):
		reg = self.register()
		doc = self.refund(reg)
		doc.reload()
		voucher = frappe.get_doc(VOUCHER, doc.payment_voucher)
		self.assertEqual((doc.status, voucher.status, voucher.total, voucher.reason, voucher.cg_clearing, self.held(reg)), ("Waiting for Payment", "Pending Approval", 4 * M, self.reason, doc.name, ("Open", 4 * M, 10 * M)))
		self.assertIn("123456", voucher.justification)
		voucher.approve()
		self.assertEqual(self.balance(self.liability), -10 * M)
		voucher.post()
		doc.reload()
		self.assertEqual((doc.status, doc.journal_entry, self.held(reg)), ("Posted", voucher.journal_entry, ("Partially Cleared", 0, 6 * M)))
		self.assertEqual((self.balance(self.liability), self.balance(voucher.bank_account)), (-6 * M, -4 * M))
		self.matched()
		return reg, doc, voucher

	def test_refund_undone(self):
		reg, doc, voucher = self.test_refund()
		self.refused(lambda: frappe.get_doc(VOUCHER, voucher.name).cancel())
		# its journal alone: to be posted again
		frappe.get_doc("Journal Entry", voucher.journal_entry).cancel()
		doc.reload()
		self.assertEqual((doc.status, doc.journal_entry, self.held(reg)), ("Waiting for Payment", None, ("Open", 4 * M, 10 * M)))
		voucher.reload()
		voucher.post()
		doc.reload()
		self.assertEqual(doc.status, "Posted")
		doc.cancel()
		self.assertEqual((frappe.db.get_value(VOUCHER, voucher.name, "docstatus"), self.held(reg), self.balance(self.liability)), (2, ("Open", 0, 10 * M), -10 * M))
		self.matched()
		again = frappe.copy_doc(frappe.get_doc(VOUCHER, voucher.name))
		again.update({"amended_from": voucher.name, "cg_clearing": doc.name, "journal_entry": None})
		# (one amended from it would pay with no clearing to follow it: Frappe refuses its link to a cancelled one)
		self.refused(again.insert, doc.name)

	def test_refund_rejected(self):
		reg = self.register()
		doc = self.refund(reg)
		doc.reload()
		frappe.get_doc(VOUCHER, doc.payment_voucher).reject("salah rekening")
		doc.reload()
		self.assertEqual((doc.status, doc.rejection_reason, self.held(reg)), ("Rejected", "salah rekening", ("Open", 0, 10 * M)))
		doc.cancel()
		self.assertEqual((frappe.db.get_value(VOUCHER, doc.payment_voucher, "docstatus"), self.held(reg)), (2, ("Open", 0, 10 * M)))

	def test_refund_refused(self):
		reg = self.register()
		self.refused(lambda: self.refund(reg, recipient_account_no=""), "Recipient Account No")
		self.refused(lambda: self.refund(reg, paid_from=self.income), "not a bank account")
		# (no reason in the settings: the app's own, made again where it is gone)
		frappe.db.delete("Payment Voucher Reason", {"name": cg_special.REFUND_REASON})
		self.settings.reload()
		self.settings.update({"refund_reason": None}).save()
		self.assertEqual(frappe.db.get_value(VOUCHER, frappe.db.get_value("CG Clearing", self.refund(reg).name, "payment_voucher"), "reason"), cg_special.REFUND_REASON)

	def test_cost_center_of_an_other_receipt(self):
		center = frappe.get_cached_value("Company", self.company, "cost_center")
		branch, other = frappe.db.get_value("Branch", {"cost_center": ["not in", ["", center]]}, ["name", "cost_center"])
		doc = self.receipt(self.register(), cost_center=other)
		self.assertEqual((doc.branch, frappe.db.get_value("Journal Entry Account", {"parent": doc.journal_entry, "account": self.income}, "cost_center")), (branch, other))

	# ---- a closed day

	def freeze(self, date=LATER):
		frappe.db.set_value("Company", self.company, "accounts_frozen_till_date", date)

	def test_register_reversed(self):
		reg = self.register()
		self.refused(lambda: reg.reverse("x"), "open day")
		self.freeze()
		reg.reload()
		reg.run_method("onload")
		self.assertTrue(reg.get("__onload").closed)
		self.refused(lambda: reg.reverse(" "), "reason")
		reg.reverse("salah catat")
		reg.reload()
		self.assertEqual((reg.status, reg.outstanding_amount, reg.active_key, str(reg.reversal_date)), ("Reversed", 0, None, str(getdate(today()))))
		self.assertEqual((self.balance(self.liability), self.bt(reg)), (0, ("Unreconciled", 10 * M)))
		self.assertEqual(frappe.db.get_value("Journal Entry", reg.journal_entry, "docstatus"), 1)
		self.assertEqual(self.acts(reg)[-1], "CG Reversed")
		self.refused(reg.cancel, "reversed already")
		self.matched()
		# (on the books until that day)
		row = next(r for r in aging({"company": self.company, "as_of_date": LATER})[1] if r.name == reg.name)
		self.assertEqual(row.outstanding, 10 * M)
		self.assertEqual([r for r in aging({"company": self.company, "as_of_date": today()})[1] if r.name == reg.name], [])
		again = self.register(frappe.get_doc("Bank Transaction", reg.bank_transaction), submit=False)
		self.assertEqual(str(again.posting_date), "2026-12-31")

	def test_invoice_clearing_reversed(self):
		reg, inv = self.register(), self.invoice(10200000)
		doc = self.clear(reg, (inv, 10200000), deductions=[{"account": self.expense, "amount": 200000}])
		self.freeze()
		doc.reload()
		doc.reverse("salah customer")
		doc.reload()
		self.assertEqual((doc.status, self.owed(inv), self.held(reg)), ("Reversed", 10200000, ("Open", 0, 10 * M)))
		self.assertEqual((self.balance(self.liability), self.balance(self.expense)), (-10 * M, 0))
		party = frappe.db.sql("select sum(debit - credit) from `tabGL Entry` where party = %s and is_cancelled = 0", self.customer)[0][0]
		self.assertEqual(flt(party), 0)
		left = frappe.db.sql("select against_voucher_no, sum(amount) from `tabPayment Ledger Entry` where party = %s and delinked = 0 group by against_voucher_no having abs(sum(amount)) > 0.5", self.customer)
		self.assertEqual([(name, flt(amount)) for name, amount in left], [(inv.name, 10200000)])
		self.matched()
		self.assertEqual(frappe.db.get_value("Sales Invoice", inv.name, "custom_payment_state"), "Not Paid")

	def test_advance_reversed(self):
		reg = self.register()
		doc = self.clear(reg, clearing_type="Customer Advance", clearing_amount=6 * M)
		self.freeze()
		doc.reload()
		doc.reverse("x")
		self.assertEqual((self.held(reg), self.balance(self.liability)), (("Open", 0, 10 * M), -10 * M))
		self.matched()

	def test_special_reversed(self):
		bank = self.origin()
		out = self.withdrawal(bank)
		reg = self.register()
		doc = self.special(reg, "Internal Transfer", transfer_out=out.name)
		self.freeze()
		doc.reverse("x")
		doc.reload()
		self.assertEqual((doc.status, self.balance(bank.account), self.balance(self.liability), frappe.db.get_value("Bank Transaction", out.name, "status")), ("Reversed", 0, -10 * M, "Unreconciled"))
		self.matched()
		self.freeze(None)
		doc = self.receipt(reg)
		self.freeze()
		doc.reverse("y")
		self.assertEqual((self.balance(self.income), self.held(reg)), (0, ("Open", 0, 10 * M)))
		self.matched()

	def test_approved_after_its_day_closed(self):
		reg = self.register()
		doc = self.receipt(reg, approve=False)
		self.freeze()
		doc.approve()
		doc.reload()
		self.assertEqual((doc.status, str(doc.posting_date)), ("Posted", "2026-12-31"))
		self.matched()

	# ---- reminded

	def test_reminder(self):
		reg = self.register()
		bells = lambda: frappe.db.count("Notification Log", {"document_name": reg.name, "for_user": "Administrator"})
		cg_special.remind()
		self.assertEqual(bells(), 0)
		reg.db_set("transaction_date", add_days(today(), -15))
		cg_special.remind()
		cg_special.remind()
		self.assertEqual((bells(), self.acts(reg)[-1]), (1, "Reminder"))
		reg.db_set("reminded_on", add_days(today(), -7))
		cg_special.remind()
		self.assertEqual(bells(), 2)
		reg.db_set("reminded_on", None)
		self.settings.reload()
		self.settings.update({"aging_alert_days": 0}).save()
		cg_special.remind()
		self.assertEqual(bells(), 2)

	# ---- booked before

	def old_journal(self, *amounts):
		center = frappe.get_cached_value("Company", self.company, "cost_center")
		rows = [{"account": self.liability, "credit_in_account_currency": amount, "cost_center": center, "user_remark": f"saldo {amount}"} for amount in amounts]
		return frappe.get_doc({"doctype": "Journal Entry", "company": self.company, "posting_date": DATE, "voucher_type": "Journal Entry", "user_remark": "Saldo lama",
			"accounts": [{"account": self.ledger, "debit_in_account_currency": sum(amounts), "cost_center": center}, *rows]}).insert().submit()  # fmt: skip

	def existing(self, journal, submit=True, **values):
		doc = frappe.get_doc({"doctype": "CG Register", "source": cg.EXISTING, "company": self.company, "journal_entry": journal.name, **values}).insert()
		return doc.submit() if submit else doc

	def test_existing_journal(self):
		journal = self.old_journal(5 * M)
		before = frappe.db.count("Journal Entry")
		doc = self.existing(journal, original_amount=3 * M, sender_name="Lama")
		self.assertEqual((doc.status, doc.outstanding_amount, doc.bank_account, doc.bank_status, frappe.db.count("Journal Entry")), ("Open", 3 * M, self.account.name, None, before))
		self.assertEqual([r["available"] for r in cg_special.journal_lines(journal.name, self.company)], [2 * M])
		self.assertEqual((doc.bank_description, doc.assigned_to), ("saldo 5000000", "Administrator"))
		self.assertIn(journal.name, [r[0] for r in cg_special.journal_query("Journal Entry", "", "name", 0, 20, {"company": self.company})])
		top = self.reconciled()[0]
		self.assertEqual((top["register"], top["ledger"], top["difference"]), (3 * M, 5 * M, 2 * M))
		self.refused(lambda: self.existing(journal, original_amount=3 * M), "at most")
		rest = self.existing(journal)
		self.assertEqual(rest.original_amount, 2 * M)
		self.refused(lambda: self.existing(journal), "nothing left")
		self.matched()
		self.refused(lambda: frappe.get_doc("Journal Entry", journal.name).cancel())
		self.clear(doc, (self.invoice(3 * M), 3 * M))
		self.matched()
		rest.cancel()
		self.assertEqual(frappe.db.get_value("Journal Entry", journal.name, "docstatus"), 1)

	def test_existing_journal_of_several_lines(self):
		journal = self.old_journal(5 * M, 2 * M)
		self.refused(lambda: self.existing(journal), "several lines")
		lines = cg_special.journal_lines(journal.name, self.company)
		self.assertEqual([r["available"] for r in lines], [5 * M, 2 * M])
		doc = self.existing(journal, journal_row=lines[1]["row"])
		self.assertEqual((doc.original_amount, doc.bank_description), (2 * M, "saldo 2000000"))

	def test_existing_journal_bank_and_day_chosen(self):
		bank = self.origin()
		doc = self.existing(self.old_journal(5 * M), bank_account=bank.name, transaction_date="2026-11-02")
		self.assertEqual((doc.bank_account, doc.bank_ledger, str(doc.transaction_date), str(doc.posting_date)), (bank.name, bank.account, "2026-11-02", DATE))

	def test_existing_journal_refused(self):
		reg = self.register()
		self.refused(lambda: self.existing(frappe.get_doc("Journal Entry", reg.journal_entry)), "own")
		journal = self.old_journal(5 * M)
		cg_special.reverse_journal(journal.name, DATE, "x")
		self.refused(lambda: self.existing(journal), "reversed")

	# ---- the approver's lists

	def test_in_the_approval_queue(self):
		from imogi_finance import approval_center
		from imogi_finance.imogi_finance.report.outstanding_approvals.outstanding_approvals import execute as waiting

		doc = self.receipt(self.register(), approve=False)
		self.assertIn("CG Clearing", [q["doctype"] for q in approval_center._readable_queues()])
		self.assertIn(doc.name, str(waiting({"approver": "Administrator"})[1]))
		self.assertEqual(approval.get_steps("CG Clearing", doc.name)[0]["state"], "waiting")

	def test_cash_cleared_and_reversed(self):
		reg = self.cash()
		doc = self.clear(reg, (self.invoice(M), M))
		self.assertEqual((frappe.db.get_value("Payment Entry", doc.payment_entry, "reference_no"), self.left(reg)[0]), (reg.name, "Partially Cleared"))
		self.matched()
		doc.cancel()
		self.freeze()
		reg.reload()
		reg.reverse("salah catat")
		self.assertEqual((self.balance(self.liability), self.balance(reg.cash_account)), (0, 0))
		self.matched()
