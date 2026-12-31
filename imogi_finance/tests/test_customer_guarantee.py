"""Customer Guarantee, stage 1 (customer_guarantee.py): money of an unknown sender booked, reconciled, looked for elsewhere, undone.
Everything inside a transaction rolled back: run with nothing committed."""

import unittest
from unittest.mock import patch

import frappe
from erpnext.accounts.doctype.bank_transaction.bank_transaction import unreconcile_transaction
from frappe.utils import flt, getdate

from imogi_finance import customer_guarantee as cg

DATE = "2026-12-29"
M = 1000000


class TestCustomerGuarantee(unittest.TestCase):
	def setUp(self):
		self.addCleanup(frappe.db.rollback)
		self.addCleanup(frappe.set_user, "Administrator")
		self.company = frappe.db.get_single_value("Global Defaults", "default_company")
		used = frappe.get_all("GL Entry", {"company": self.company}, pluck="account", distinct=True) or [""]
		free = lambda **values: frappe.get_all("Account", {"company": self.company, "is_group": 0, "disabled": 0, "name": ["not in", used], **values}, pluck="name", order_by="name")
		self.ledger, self.other = free(account_type="Bank")[:2]
		self.liability = free(root_type="Liability", account_type="Current Liability")[0]
		bank = frappe.get_doc({"doctype": "Bank", "bank_name": "Test CG Bank"}).insert()
		self.account = frappe.get_doc(
			{"doctype": "Bank Account", "account_name": "Test CG", "bank": bank.name, "is_company_account": 1, "company": self.company, "account": self.ledger}
		).insert(ignore_mandatory=True)
		frappe.db.delete("CG Settings", {"company": self.company})
		self.settings = frappe.get_doc(
			{"doctype": "CG Settings", "company": self.company, "enabled": 1, "cg_account": self.liability, "default_responsible": "Administrator", "aging_alert_days": 14}
		).insert()

	def transaction(self, amount=10 * M, submit=True, **values):
		doc = frappe.get_doc(
			{"doctype": "Bank Transaction", "date": DATE, "bank_account": self.account.name, "company": self.company, "currency": "IDR",
				"deposit": amount, "description": "TRSF E-BANKING CR 2912 BUDI", "bank_party_name": "BUDI TESTING", "reference_number": "REF-1", **values}
		).insert()  # fmt: skip
		return doc.submit() if submit else doc

	def register(self, bt=None, submit=True, **values):
		bt = bt or self.transaction()
		doc = frappe.get_doc({"doctype": "CG Register", "bank_transaction": bt.name, **values}).insert()
		return doc.submit() if submit else doc

	def payment(self, amount=10 * M, paid_to=None, **values):
		customer = frappe.db.get_value("Customer", {"disabled": 0})
		doc = frappe.get_doc(
			{"doctype": "Payment Entry", "payment_type": "Receive", "party_type": "Customer", "party": customer, "company": self.company, "posting_date": DATE,
				"paid_from": frappe.get_cached_value("Company", self.company, "default_receivable_account"), "paid_to": paid_to or self.ledger,
				"paid_amount": amount, "received_amount": amount, "source_exchange_rate": 1, "target_exchange_rate": 1, "reference_no": "X", "reference_date": DATE,
				"cost_center": frappe.get_cached_value("Company", self.company, "cost_center"), **values}
		)  # fmt: skip
		doc.flags.ignore_mandatory = True
		doc.insert()
		# (the site's own account for its mode of payment)
		if doc.paid_to != (paid_to or self.ledger):
			doc.db_set("paid_to", paid_to or self.ledger)
		return doc.submit()

	def balance(self, account):
		return flt(frappe.db.sql("select sum(debit - credit) from `tabGL Entry` where account = %s and is_cancelled = 0", account)[0][0])

	def bt(self, doc):
		return frappe.db.get_value("Bank Transaction", doc.bank_transaction, ["status", "unallocated_amount"])

	def refused(self, call, *words):
		frappe.db.savepoint("refused")
		with self.assertRaises(frappe.ValidationError) as caught:
			call()
		frappe.db.rollback(save_point="refused")
		for word in words:
			self.assertIn(word, str(caught.exception))

	# ---- booked

	def test_booked_and_reconciled(self):
		doc = self.register()
		journal = frappe.get_doc("Journal Entry", doc.journal_entry)
		self.assertEqual([(r.account, r.debit, r.credit) for r in journal.accounts], [(self.ledger, 10 * M, 0), (self.liability, 0, 10 * M)])
		self.assertEqual((journal.cg_register, journal.voucher_type, journal.cheque_no, str(journal.posting_date)), (doc.name, "Bank Entry", "REF-1", DATE))
		self.assertEqual(str(frappe.db.get_value("Journal Entry", journal.name, "clearance_date")), DATE)
		self.assertEqual((self.balance(self.ledger), self.balance(self.liability)), (10 * M, -10 * M))
		doc.reload()
		self.assertEqual((doc.status, doc.outstanding_amount, doc.cleared_amount, doc.identification_status, doc.bank_status), ("Open", 10 * M, 0, "Unidentified", "Reconciled"))
		self.assertEqual((doc.sender_name, doc.assigned_to, doc.company), ("BUDI TESTING", "Administrator", self.company))
		self.assertEqual(self.bt(doc), ("Reconciled", 0))
		line = frappe.get_all("CG Activity", {"cg_register": doc.name}, ["activity", "amount", "outstanding_amount", "user"])
		self.assertEqual(line, [{"activity": "Received", "amount": 10 * M, "outstanding_amount": 10 * M, "user": "Administrator"}])

	def test_company_branch_unless_chosen(self):
		center = frappe.get_cached_value("Company", self.company, "cost_center")
		doc = self.register(submit=False)
		self.assertEqual((doc.cost_center, doc.branch), (center, cg.branch_of(center)))
		branch, other = frappe.db.get_value("Branch", {"cost_center": ["not in", ["", center]]}, ["name", "cost_center"])
		doc = self.register(self.transaction(reference_number="REF-2", description="B"), branch=branch)
		self.assertEqual((doc.branch, doc.cost_center), (branch, other))
		self.assertEqual({r.cost_center for r in frappe.get_doc("Journal Entry", doc.journal_entry).accounts}, {other})

	def test_what_is_sent_is_not_trusted(self):
		doc = self.register(submit=False, original_amount=1, cg_account=self.other, status="Cleared", cleared_amount=5, sender_name="Lain")
		self.assertEqual((doc.original_amount, doc.cg_account, doc.status, doc.cleared_amount, doc.sender_name), (10 * M, self.liability, "Draft", 0, "BUDI TESTING"))

	def test_only_what_is_left_of_a_part_matched_one(self):
		bt = self.transaction()
		pay = self.payment(4 * M)
		bt.add_payment_entries([{"payment_doctype": "Payment Entry", "payment_name": pay.name}])
		bt.save()
		doc = self.register(bt)
		self.assertEqual((doc.original_amount, self.balance(self.liability), self.bt(doc)), (6 * M, -6 * M, ("Reconciled", 0)))
		doc.cancel()
		self.assertEqual(self.bt(doc), ("Unreconciled", 6 * M))

	# ---- refused

	def test_refused_transactions(self):
		draft = self.transaction(submit=False)
		self.refused(lambda: self.register(draft), "not submitted")
		out = self.transaction(0, withdrawal=5 * M)
		self.refused(lambda: self.register(out), "not money received")
		bt = self.transaction()
		pay = self.payment()
		bt.add_payment_entries([{"payment_doctype": "Payment Entry", "payment_name": pay.name}])
		bt.save()
		self.refused(lambda: self.register(bt), "matched with a voucher")

	def test_one_register_a_transaction(self):
		first = self.register(submit=False)
		bt = frappe.get_doc("Bank Transaction", first.bank_transaction)
		self.refused(lambda: self.register(bt), first.name)
		# (past the check, the database refuses it)
		with patch("imogi_finance.customer_guarantee.problem_of", lambda *a: None):
			frappe.db.savepoint("twin")
			with self.assertRaises(frappe.UniqueValidationError):
				self.register(bt)
			frappe.db.rollback(save_point="twin")
		first.discard()
		self.assertTrue(self.register(bt).journal_entry)

	def test_transaction_matched_meanwhile(self):
		doc = self.register(submit=False)
		doc.original_amount = 9 * M
		self.refused(lambda: cg.lock(doc), "changed meanwhile")

	def test_off(self):
		self.settings.update({"enabled": 0}).save()
		bt = self.transaction()
		self.refused(lambda: self.register(bt), "off")

	def test_settings_account(self):
		payable = frappe.db.get_value("Account", {"company": self.company, "account_type": "Payable", "is_group": 0})
		for account in (payable, self.ledger, frappe.db.get_value("Account", {"company": self.company, "root_type": "Liability", "is_group": 1})):
			self.refused(lambda account=account: self.settings.update({"cg_account": account}).save())
			self.settings.reload()

	# ---- the same money elsewhere

	def why(self, doc):
		return [(row["doctype"], row["name"]) for row in cg.similar_to(doc)]

	def test_same_money_needs_a_reason(self):
		pay = self.payment()
		doc = self.register(submit=False)
		self.assertEqual(self.why(doc), [("Payment Entry", pay.name)])
		self.refused(doc.submit, "same amount")
		doc.reload()
		doc.proceed_reason = "Sudah ditanya, beda orang"
		doc.submit()
		self.assertEqual(frappe.db.get_value("CG Activity", {"cg_register": doc.name}, "note"), "Sudah ditanya, beda orang")

	def test_same_money_on_another_bank(self):
		pay = self.payment(paid_to=self.other)
		far = self.payment(paid_to=self.other, posting_date="2026-12-20")
		doc = self.register(submit=False)
		self.assertEqual(self.why(doc), [("Payment Entry", pay.name)])
		self.assertNotIn(far.name, str(self.why(doc)))

	def test_not_the_same_money(self):
		self.payment(9 * M)
		self.payment(posting_date="2026-12-10")
		self.assertEqual(self.why(self.register(submit=False)), [])

	def test_same_line_twice(self):
		bt = self.transaction()
		again = self.transaction()
		doc = self.register(bt, submit=False)
		self.assertEqual(self.why(doc), [("Bank Transaction", again.name)])
		# (the same amount of someone else is not the same line)
		frappe.db.set_value("Bank Transaction", again.name, {"description": "LAIN", "reference_number": "REF-9"})
		self.assertEqual(self.why(doc), [])

	def test_a_journal_of_the_same_amount(self):
		first = self.register()
		frappe.db.set_value("Journal Entry", first.journal_entry, "clearance_date", None)
		doc = self.register(self.transaction(description="LAIN", reference_number="REF-9"), submit=False)
		self.assertEqual(self.why(doc), [("Journal Entry", first.journal_entry)])

	def test_known_owner(self):
		row = frappe.db.get_value("Sales Invoice", {"docstatus": 1, "company": self.company, "is_return": 0, "outstanding_amount": [">", 0]}, ["name", "outstanding_amount", "customer_name"], as_dict=True)
		if not row:
			self.skipTest("no open invoice")
		found = cg.describe(self.transaction(row.outstanding_amount, description=f"BAYAR {row.name}").name)
		self.assertIn(row.name, [r["name"] for r in found["known"]])
		self.assertEqual(cg.describe(self.transaction(row.outstanding_amount, reference_number="Z").name)["known"], [])

	# ---- closed days

	def test_booked_on_the_first_open_day(self):
		with patch("imogi_finance.customer_guarantee.closed_until", lambda account: getdate("2026-12-29")):
			doc = self.register()
		self.assertEqual((str(getdate(doc.transaction_date)), str(getdate(doc.posting_date))), (DATE, "2026-12-30"))
		self.assertEqual(self.bt(doc)[0], "Reconciled")
		frappe.db.set_value("Company", self.company, "accounts_frozen_till_date", "2026-12-30")
		self.assertEqual(str(cg.open_day(self.ledger, self.company, DATE)), "2026-12-31")

	def test_cancel_on_a_closed_day(self):
		doc = self.register()
		with patch("imogi_finance.cash_bank.closed_until", lambda account: getdate("2026-12-30")), patch("frappe.db.get_value", wraps=frappe.db.get_value):
			self.refused(doc.cancel, "closed")

	# ---- undone

	def test_cancel_undoes_both(self):
		doc = self.register()
		doc.cancel()
		doc.reload()
		self.assertEqual((doc.status, doc.outstanding_amount, doc.active_key, doc.aging_days), ("Cancelled", 0, None, 0))
		self.assertEqual((frappe.db.get_value("Journal Entry", doc.journal_entry, "docstatus"), self.balance(self.liability), self.bt(doc)), (2, 0, ("Unreconciled", 10 * M)))
		self.assertEqual(frappe.get_all("CG Activity", {"cg_register": doc.name}, pluck="activity", order_by="name"), ["Received", "CG Cancelled"])
		again = self.register(frappe.get_doc("Bank Transaction", doc.bank_transaction))
		self.assertEqual(self.balance(self.liability), -10 * M)
		return again

	def test_amended(self):
		doc = self.register()
		doc.cancel()
		new = frappe.copy_doc(doc)
		# (as the form's onload leaves it: the cancelled journal is refused by Frappe before anything here runs)
		new.update({"amended_from": doc.name, "journal_entry": None})
		new.insert()
		self.assertEqual((new.status, new.journal_entry, new.outstanding_amount), ("Draft", None, 10 * M))
		new.submit()
		self.assertNotEqual(new.journal_entry, doc.journal_entry)

	def test_not_cancelled_while_used(self):
		doc = self.register()
		doc.db_set("reserved_amount", M)
		self.refused(doc.cancel, "cancel that first")

	def test_its_vouchers_are_not_undone_alone(self):
		doc = self.register()
		self.refused(lambda: frappe.get_doc("Journal Entry", doc.journal_entry).cancel())
		self.refused(lambda: frappe.get_doc("Bank Transaction", doc.bank_transaction).cancel())
		self.refused(lambda: unreconcile_transaction(doc.bank_transaction))
		self.assertEqual(self.bt(doc), ("Reconciled", 0))

	# ---- the form and list

	def test_describe_and_query(self):
		bt = self.transaction()
		names = lambda txt="": [row[0] for row in cg.transaction_query("Bank Transaction", txt, "name", 0, 20, {})]
		self.assertIn(bt.name, names("BUDI TES"))
		found = cg.describe(bt.name)
		self.assertEqual((found["values"]["original_amount"], found["similar"], found["defaults"]["assigned_to"]), (10 * M, [], "Administrator"))
		cg.transaction_onload(bt)
		self.assertTrue(bt.get("__onload").cg_candidate)
		doc = self.register(bt)
		bt.reload()
		cg.transaction_onload(bt)
		self.assertFalse(bt.get("__onload").cg_candidate)
		self.assertNotIn(bt.name, names())
		self.assertIn(doc.name, cg.describe(bt.name)["problem"])

	def test_late(self):
		doc = self.register()
		for days, late in ((14, 0), (15, 14)):
			doc.transaction_date = frappe.utils.add_days(frappe.utils.today(), -days)
			doc.run_method("onload")
			self.assertEqual((doc.aging_days, doc.get("__onload").late), (days, late))

	def test_figures(self):
		try:
			from otobitz_integration.list_kpi import get_cards
		except ImportError:
			self.skipTest("without otobitz_integration")
		before = {c["key"]: c["value"] for c in get_cards("CG Register")}
		self.register()
		after = {c["key"]: c["value"] for c in get_cards("CG Register")}
		self.assertEqual((after["open"] - before["open"], after["total"] - before["total"], list(after)), (1, 10 * M, ["open", "partially cleared", "total"]))
		self.assertEqual([c["key"] for c in get_cards("CG Activity", master=1)], ["all", "new", "mine"])

	# ---- cash handed over

	def cash(self, submit=True, **values):
		account = frappe.get_all(
			"Account", {"company": self.company, "account_type": "Cash", "is_group": 0, "disabled": 0, "name": ["not in", frappe.get_all("GL Entry", {"company": self.company}, pluck="account", distinct=True) or [""]]}, pluck="name", order_by="name", limit=1
		)[0]
		doc = frappe.get_doc(
			{"doctype": "CG Register", "source": "Cash", "company": self.company, "cash_account": account, "transaction_date": DATE, "original_amount": 3 * M, "sender_name": "Titipan", "evidence": "https://example.com/tanda-terima.jpg", **values}
		).insert()  # fmt: skip
		return doc.submit() if submit else doc

	def test_cash(self):
		doc = self.cash()
		journal = frappe.get_doc("Journal Entry", doc.journal_entry)
		self.assertEqual([(r.account, r.debit, r.credit) for r in journal.accounts], [(doc.cash_account, 3 * M, 0), (self.liability, 0, 3 * M)])
		self.assertEqual((journal.voucher_type, doc.status, doc.bank_ledger, doc.bank_status, doc.bank_account), ("Cash Entry", "Open", doc.cash_account, None, None))
		doc.cancel()
		self.assertEqual((self.balance(self.liability), self.balance(doc.cash_account)), (0, 0))

	def test_cash_refused(self):
		self.refused(lambda: self.cash(cash_account=self.ledger), "Cash Account")
		self.refused(lambda: self.cash(original_amount=0), "above zero")
		self.refused(lambda: self.cash(transaction_date=frappe.utils.add_days(frappe.utils.today(), 1)), "to come")
		self.refused(lambda: self.cash(evidence=None), "Evidence")

	def test_cash_booked_already(self):
		doc = self.cash(submit=False)
		pay = self.payment(3 * M, paid_to=doc.cash_account)
		self.assertEqual(self.why(doc), [("Payment Entry", pay.name)])
		self.refused(doc.submit, "same amount")
		found = cg.describe_cash(self.company, doc.cash_account, 3 * M, DATE)
		self.assertEqual([row["name"] for row in found["similar"]], [pay.name])
		self.assertEqual(cg.describe_cash(self.company)["similar"], [])
