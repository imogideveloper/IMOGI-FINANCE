"""Customer Guarantee, stage 2 (cg_clearing.py): its money given to a customer's invoices or as their advance, undone, suggested, aged
and reconciled. Everything inside a transaction rolled back: run with nothing committed."""

from unittest.mock import patch

import frappe
from frappe.utils import add_days, flt, formatdate

from imogi_finance import cg_clearing as clearing
from imogi_finance import customer_guarantee as cg
from imogi_finance.imogi_finance.report.cg_aging.cg_aging import execute as aging
from imogi_finance.imogi_finance.report.cg_reconciliation.cg_reconciliation import execute as reconciliation
from imogi_finance.tests.test_customer_guarantee import DATE, M, TestCustomerGuarantee

LATER = "2026-12-30"


class TestCGClearing(TestCustomerGuarantee):
	def setUp(self):
		super().setUp()
		self.customer = self.new_customer("Bengkel Sumber Rejeki Uji")
		self.expense = frappe.db.get_value("Account", {"company": self.company, "root_type": "Expense", "is_group": 0, "disabled": 0, "account_type": ["in", ["", "Expense Account"]]})
		self.debtors = frappe.db.get_value("Sales Invoice", {"docstatus": 1, "company": self.company}, "debit_to")

	def new_customer(self, name):
		doc = frappe.get_doc({"doctype": "Customer", "customer_name": name, "customer_type": "Company"})
		doc.flags.ignore_mandatory = True
		return doc.insert().name

	def invoice(self, amount, customer=None, date=DATE, branch=None, **values):
		"""an unpaid invoice as the ledger has it, without the site's own rules for making one"""
		customer = customer or self.customer
		doc = frappe.get_doc(
			{"doctype": "Sales Invoice", "customer": customer, "customer_name": frappe.db.get_value("Customer", customer, "customer_name"), "company": self.company,
				"posting_date": date, "due_date": date, "currency": "IDR", "conversion_rate": 1, "debit_to": self.debtors, "party_account_currency": "IDR",
				"custom_otobitz_branch": branch, "grand_total": amount, "base_grand_total": amount, "net_total": amount, "base_net_total": amount, "outstanding_amount": amount,
				"docstatus": 1, "status": "Unpaid", **values}
		)  # fmt: skip
		doc.name = f"TES-INV-{frappe.generate_hash(length=8).upper()}"
		doc.db_insert()
		shared = {"company": self.company, "posting_date": date, "account": self.debtors, "party_type": "Customer", "party": customer, "voucher_type": "Sales Invoice",
			"voucher_no": doc.name, "against_voucher_type": "Sales Invoice", "against_voucher_no": doc.name}  # fmt: skip
		frappe.get_doc({"doctype": "Payment Ledger Entry", **shared, "account_type": "Receivable", "amount": amount, "amount_in_account_currency": amount, "account_currency": "IDR", "docstatus": 1, "name": frappe.generate_hash(length=12)}).db_insert()
		return doc

	def clear(self, register, *lines, submit=True, **values):
		doc = frappe.get_doc(
			{"doctype": "CG Clearing", "cg_register": register.name, "clearing_type": "Invoice", "customer": self.customer, "posting_date": LATER,
				"invoices": [{"sales_invoice": inv.name, "allocated_amount": amount} for inv, amount in lines], **values}
		).insert()  # fmt: skip
		return doc.submit() if submit else doc

	def left(self, register):
		return frappe.db.get_value("CG Register", register.name, ["status", "cleared_amount", "outstanding_amount", "identification_status"])

	def owed(self, invoice):
		return flt(frappe.db.get_value("Sales Invoice", invoice.name, "outstanding_amount"))

	# ---- to invoices

	def test_pays_an_invoice(self):
		reg, inv = self.register(), self.invoice(10 * M)
		doc = self.clear(reg, (inv, 10 * M))
		self.assertEqual((doc.status, doc.clearing_amount, doc.remaining_amount, self.owed(inv)), ("Posted", 10 * M, 0, 0))
		self.assertEqual(self.left(reg), ("Cleared", 10 * M, 0, "Identified"))
		pay = frappe.get_doc("Payment Entry", doc.payment_entry)
		self.assertEqual((pay.docstatus, pay.payment_type, pay.paid_to, pay.paid_from, pay.unallocated_amount, pay.cg_clearing), (1, "Receive", self.liability, self.debtors, 0, doc.name))
		self.assertEqual({(r.account, r.debit, r.credit) for r in frappe.get_all("GL Entry", {"voucher_no": pay.name}, ["account", "debit", "credit"])}, {(self.liability, 10 * M, 0), (self.debtors, 0, 10 * M)})
		self.assertEqual(self.balance(self.liability), 0)
		self.assertEqual(frappe.get_all("CG Activity", {"cg_register": reg.name}, ["activity", "amount", "outstanding_amount", "cg_clearing"], order_by="name")[-1],
			{"activity": "Cleared", "amount": 10 * M, "outstanding_amount": 0, "cg_clearing": doc.name})  # fmt: skip
		return reg, inv, doc

	def test_the_invoice_reads_paid(self):
		_reg, inv, _doc = self.test_pays_an_invoice()
		self.assertEqual(frappe.db.get_value("Sales Invoice", inv.name, "custom_payment_state"), "Paid")

	def test_in_parts_over_several(self):
		reg, one, two = self.register(), self.invoice(4 * M), self.invoice(9 * M)
		self.clear(reg, (one, 4 * M))
		self.assertEqual(self.left(reg), ("Partially Cleared", 4 * M, 6 * M, "Partially Identified"))
		self.refused(lambda: self.clear(reg, (two, 7 * M)), "left")
		self.clear(reg, (two, 6 * M))
		self.assertEqual((self.left(reg)[0], self.owed(two)), ("Cleared", 3 * M))
		self.refused(lambda: self.clear(reg, (two, M)), "nothing left")

	def test_deductions(self):
		reg, inv = self.register(), self.invoice(10200000)
		doc = self.clear(reg, (inv, 10200000), deductions=[{"account": self.expense, "amount": 200000, "description": "PPh 23"}])
		self.assertEqual((doc.allocated_total, doc.deduction_total, doc.clearing_amount, self.owed(inv), self.balance(self.liability)), (10200000, 200000, 10 * M, 0, 0))
		row = frappe.db.get_value("GL Entry", {"voucher_no": doc.payment_entry, "account": self.expense}, ["debit", "cost_center"])
		self.assertEqual(row, (200000, doc.cost_center))
		reg = self.register(self.transaction(reference_number="R2", description="B"))
		self.refused(lambda: self.clear(reg, (self.invoice(M), M), deductions=[{"account": self.ledger, "amount": 1000}]), "deduction")
		self.refused(lambda: self.clear(reg, (self.invoice(M), M), deductions=[{"account": self.expense, "amount": M}]), "above zero")

	def test_refused_invoices(self):
		reg, inv = self.register(), self.invoice(3 * M)
		self.refused(lambda: self.clear(reg, (inv, 4 * M)), "left to pay")
		self.refused(lambda: self.clear(reg, (inv, M), (inv, M)), "twice")
		self.refused(lambda: self.clear(reg, (self.invoice(M, customer=self.new_customer("Orang Lain Uji")), M)), "not a submitted invoice")
		self.refused(lambda: self.clear(reg, (self.invoice(M, outstanding_amount=0), M)), "paid already")
		self.refused(lambda: self.clear(reg), "Choose the invoices")
		self.refused(lambda: self.clear(reg, (inv, M), posting_date="2026-12-01"), "not cleared before")

	def test_what_is_sent_is_not_trusted(self):
		reg, inv = self.register(), self.invoice(3 * M)
		doc = self.clear(reg, (inv, 3 * M), submit=False, status="Posted", clearing_amount=1, cg_account=self.other, receivable_account=self.other, available_amount=99 * M)
		self.assertEqual((doc.status, doc.clearing_amount, doc.cg_account, doc.receivable_account, doc.available_amount), ("Draft", 3 * M, self.liability, self.debtors, 10 * M))

	def test_two_drafts_of_the_same_money(self):
		reg, one, two = self.register(), self.invoice(8 * M), self.invoice(8 * M)
		first, second = self.clear(reg, (one, 8 * M), submit=False), self.clear(reg, (two, 8 * M), submit=False)
		first.submit()
		self.refused(second.submit, "left")
		# (past the first check, what is locked decides)
		with patch("imogi_finance.cg_clearing.fill", lambda doc: None):
			second.reload()
			self.refused(second.submit, "left now")

	def test_invoice_paid_meanwhile(self):
		reg, inv = self.register(), self.invoice(5 * M)
		doc = self.clear(reg, (inv, 5 * M), submit=False)
		frappe.db.set_value("Sales Invoice", inv.name, "outstanding_amount", 2 * M)
		with patch("imogi_finance.cg_clearing.fill", lambda doc: None):
			self.refused(doc.submit, "left to pay now")

	def test_branch_of_the_invoice(self):
		center = frappe.get_cached_value("Company", self.company, "cost_center")
		branch, other = frappe.db.get_value("Branch", {"cost_center": ["not in", ["", center]]}, ["name", "cost_center"])
		reg = self.register()
		doc = self.clear(reg, (self.invoice(M, branch=branch), M))
		self.assertEqual((doc.branch, doc.cost_center), (branch, other))
		self.assertEqual(frappe.db.get_value("Payment Entry", doc.payment_entry, ["custom_otobitz_branch", "cost_center"]), (branch, other))
		# (of two branches: where the money waits)
		doc = self.clear(reg, (self.invoice(M, branch=branch), M), (self.invoice(M), M), submit=False)
		self.assertEqual(doc.branch, reg.branch)
		# (the form fills it the same way, before anything is saved)
		self.assertEqual(clearing.customer_values(reg.name, self.customer)["branch"], reg.branch)
		self.assertEqual(clearing.customer_values(reg.name, self.customer, chosen=doc.invoices[0].sales_invoice)["branch"], branch)

	# ---- as an advance

	def test_advance(self):
		reg = self.register()
		doc = self.clear(reg, clearing_type="Customer Advance", clearing_amount=6 * M)
		pay = frappe.get_doc("Payment Entry", doc.payment_entry)
		self.assertEqual((pay.unallocated_amount, pay.references, pay.paid_to), (6 * M, [], self.liability))
		self.assertEqual((self.left(reg)[:3], self.balance(self.liability)), (("Partially Cleared", 6 * M, 4 * M), -4 * M))
		self.refused(lambda: self.clear(reg, clearing_type="Customer Advance", clearing_amount=5 * M), "left")
		self.refused(lambda: self.clear(reg, clearing_type="Customer Advance"), "above zero")

	def test_advance_on_an_order(self):
		order = frappe.db.get_value("Sales Order", {"docstatus": 1, "company": self.company, "status": ["not in", ["Closed", "Completed"]], "advance_paid": 0, "per_billed": 0, "grand_total": [">", 0]}, ["name", "customer", "grand_total"], as_dict=True)
		if not order:
			self.skipTest("no open order")
		reg = self.register()
		self.refused(lambda: self.clear(reg, clearing_type="Customer Advance", clearing_amount=M, sales_order=order.name), "not an open Sales Order")
		amount = min(flt(order.grand_total), 10 * M)
		doc = self.clear(reg, clearing_type="Customer Advance", clearing_amount=amount, sales_order=order.name, customer=order.customer)
		self.assertEqual(flt(frappe.db.get_value("Sales Order", order.name, "advance_paid")), amount)
		return doc

	# ---- the same money booked otherwise

	def test_a_payment_of_the_same_amount(self):
		reg, inv = self.register(), self.invoice(10 * M)
		pay = self.payment(party=self.customer)
		doc = self.clear(reg, (inv, 10 * M), submit=False)
		self.assertEqual(doc.duplicate_of, pay.name)
		self.refused(doc.submit, pay.name)
		doc.reload()
		doc.proceed_reason = "Dua kali bayar"
		doc.submit()
		self.assertEqual(self.left(reg)[0], "Cleared")
		self.assertIn("Dua kali bayar", frappe.db.get_value("CG Activity", {"cg_clearing": doc.name}, "note"))

	# ---- undone

	def test_cancelled(self):
		reg, inv, doc = self.test_pays_an_invoice()
		self.refused(lambda: frappe.get_doc("Payment Entry", doc.payment_entry).cancel())
		reg.reload()
		self.refused(reg.cancel, "cancel that first")
		doc.reload()
		doc.cancel()
		self.assertEqual((frappe.db.get_value("CG Clearing", doc.name, "status"), frappe.db.get_value("Payment Entry", doc.payment_entry, "docstatus")), ("Cancelled", 2))
		self.assertEqual((self.left(reg), self.owed(inv), self.balance(self.liability)), (("Open", 0, 10 * M, "Unidentified"), 10 * M, -10 * M))
		self.assertEqual(frappe.get_all("CG Activity", {"cg_register": reg.name}, pluck="activity", order_by="name"), ["Received", "Cleared", "Clearing Cancelled"])
		reg.reload()
		reg.cancel()
		self.assertEqual(self.balance(self.liability), 0)

	def test_told_on_the_invoice(self):
		def told():
			doc = frappe.get_doc("Sales Invoice", inv.name)
			doc.run_method("onload")
			return doc.get("__onload", {}).get("cg_paid")

		inv, one, two = self.invoice(15 * M), self.register(), self.register(self.transaction(5 * M, reference_number="REF-2"))
		self.assertIsNone(told())
		first = self.clear(one, (inv, 10 * M))
		self.assertEqual([(row.clearing, row.register, row.amount) for row in told()["rows"]], [(first.name, one.name, 10 * M)])
		second = self.clear(two, (inv, 5 * M))
		self.assertEqual([(row.clearing, row.register, row.amount) for row in told()["rows"]], [(first.name, one.name, 10 * M), (second.name, two.name, 5 * M)])
		self.assertEqual((told()["advance"], self.owed(inv)), (0, 0))
		second.reload()
		second.cancel()
		self.assertEqual(([row.clearing for row in told()["rows"]], self.owed(inv)), ([first.name], 5 * M))

	def test_detached(self):
		_reg, _inv, doc = self.test_pays_an_invoice()
		self.assertEqual(clearing.detached_from(doc), 0)
		frappe.db.delete("Payment Entry Reference", {"parent": doc.payment_entry})
		self.assertEqual(clearing.detached_from(doc), 10 * M)

	# ---- receipts

	def test_through_the_receipt(self):
		reg, billed, other = self.register(), self.invoice(4 * M), self.invoice(5 * M)
		self.assertEqual(clearing.customer_values(reg.name, self.customer)["has_receipt"], 0)
		with patch("imogi_finance.cg_clearing.open_receipts", lambda *a: ["KW-1"]), patch("imogi_finance.cg_clearing.billed_by", lambda receipt: {billed.name} if receipt else None):
			found = clearing.customer_values(reg.name, self.customer)
			self.assertEqual((found["has_receipt"], found["customer_receipt"], [r["sales_invoice"] for r in found["invoices"]]), (1, "KW-1", [billed.name]))
			doc = frappe.get_doc({"doctype": "CG Clearing", "cg_register": reg.name, "clearing_type": "Invoice", "customer": self.customer, "posting_date": LATER, "customer_receipt": "KW-1",
				"invoices": [{"sales_invoice": other.name, "allocated_amount": M}]})  # fmt: skip
			self.refused(lambda: clearing.fill(doc), "is not on")

	# ---- suggested

	def test_likely_invoices(self):
		reg = self.register()
		old, same, late = self.invoice(4 * M, date="2026-12-01"), self.invoice(10 * M), self.invoice(9 * M, date="2026-12-20")
		pick = lambda **v: [(r["sales_invoice"], r["allocated_amount"]) for r in clearing.customer_values(reg.name, self.customer, **v)["invoices"]]
		self.assertEqual(pick(), [(same.name, 10 * M)])
		self.assertEqual(pick(chosen=late.name), [(late.name, 9 * M)])
		frappe.db.set_value("Sales Invoice", same.name, "outstanding_amount", 0)
		self.assertEqual(pick(), [(old.name, 4 * M), (late.name, 6 * M)])

	def test_suggested_on_the_register(self):
		inv, part = self.invoice(10 * M), self.invoice(3 * M)
		reg = self.register(self.transaction(description=f"BAYAR {part.name}", bank_party_name="BENGKEL SUMBER REJEKI UJI", reference_number="S1"), proceed_reason="x")
		reg.run_method("onload")
		found = {row["name"]: row for row in reg.get("__onload").suggestions}
		self.assertEqual([found[n.name]["strong"] for n in (inv, part)], [True, True])
		self.assertEqual((found[inv.name]["customer"], found[inv.name]["clearing_type"]), (self.customer, "Invoice"))
		self.assertEqual(reg.get("__onload").suggestions[0]["name"], part.name)
		self.assertIn("nomornya", found[part.name]["why"].lower())
		# (an amount alone: a maybe)
		reg = self.register(self.transaction(10 * M, description="X", bank_party_name="ENTAH SIAPA", reference_number="S2"))
		self.assertEqual([row["strong"] for row in cg.suggestions(reg) if row["name"] == inv.name], [False])

	def test_queries(self):
		one, two = self.invoice(M), self.invoice(2 * M)
		filters = {"customer": self.customer, "company": self.company, "taken": [one.name]}
		self.assertEqual([r[0] for r in clearing.invoice_query("Sales Invoice", "", "name", 0, 20, filters)], [two.name])
		self.assertEqual(clearing.invoice_details(one.name)["outstanding_amount"], M)

	# ---- reports

	def test_choices_told(self):
		"""a choice says its date, its amount and whose it is, and is found by them"""
		reg, inv = self.register(self.transaction(7 * M + 77)), self.invoice(9 * M + 99)
		self.clear(reg, (inv, 2 * M))
		pick = lambda query, txt="", **filters: dict(query("", txt, "name", 0, 50, {"company": self.company, "customer": self.customer, **filters}))
		told = pick(clearing.register_query, "5.000.077")[reg.name]
		self.assertEqual(told.split(" · ")[:3], [formatdate(DATE), "Rp 5.000.077", "BUDI TESTING"])
		self.assertIn(reg.name, pick(clearing.register_query, "budi testing"))
		self.assertNotIn(reg.name, pick(clearing.register_query, "no such sender"))
		told = pick(clearing.invoice_query, "Rp 7.000.099")[inv.name]
		self.assertEqual(told.split(" · ")[:2], [formatdate(DATE), "Rp 7.000.099"])
		self.assertIn("Rp 9.000.099", told)
		# the customer: what they owe, found by their invoice too; one who owes nothing after those who do
		other = self.new_customer("Bengkel Tanpa Tagihan Uji")
		for txt in ("sumber rejeki uji", inv.name, "7.000.099"):
			self.assertEqual(pick(clearing.customer_query, txt)[self.customer].split(" · ")[:2], ["1 belum lunas", "Rp 7.000.099"])
		self.assertEqual(list(pick(clearing.customer_query, "Uji"))[-1:], [other])
		pages = [row[0] for start in range(0, 200, 7) for row in clearing.customer_query("", "", "name", start, 7, {"company": self.company})]
		self.assertEqual((len(pages), len(set(pages))), (frappe.db.count("Customer", {"disabled": 0}),) * 2)
		self.assertIn("Rp 5.000.000", clearing.describe_payment(self.clear(reg, (inv, 5 * M)).payment_entry))

	def reconciled(self, as_of_date="2026-12-31", **values):
		"""this test's own account: its row and its bank's, or its vouchers"""
		rows = reconciliation({"company": self.company, "as_of_date": as_of_date, **values})[1]
		return [row for row in rows if self.liability in (row.get("label"), row.get("account")) or row.get("received_in") == self.ledger]

	def test_aging(self):
		reg, inv = self.register(), self.invoice(4 * M)
		self.clear(reg, (inv, 4 * M))
		run = lambda **v: aging({"company": self.company, **v})
		row = next(r for r in run(as_of_date="2026-12-31")[1] if r.name == reg.name)
		self.assertEqual((row.cleared, row.outstanding, row.days, row.late), (4 * M, 6 * M, 2, 0))
		# (as of the day before its clearing: whole)
		self.assertEqual(next(r for r in run(as_of_date=DATE)[1] if r.name == reg.name).outstanding, 10 * M)
		self.assertEqual([r for r in run(as_of_date="2026-12-28")[1] if r.name == reg.name], [])
		rows = run(as_of_date=add_days(DATE, 15), older_than="limit")
		self.assertEqual([(r.name, r.late) for r in rows[1]], [(reg.name, 1)])
		self.assertIn("6.000.000", rows[4][3]["value"])
		self.assertEqual(run(as_of_date=add_days(DATE, 15), older_than="30")[1], [])
		self.clear(reg, (self.invoice(6 * M), 6 * M))
		self.assertEqual([r for r in run(as_of_date="2026-12-31")[1] if r.name == reg.name], [])

	def test_reconciliation(self):
		reg, inv = self.register(), self.invoice(4 * M)
		doc = self.clear(reg, (inv, 4 * M))
		run = self.reconciled
		top, bank = run()
		self.assertEqual((top["register"], top["ledger"], top["difference"], top["count"]), (6 * M, 6 * M, 0, 1))
		self.assertEqual((bank["received_in"], bank["register"]), (self.ledger, 6 * M))
		self.assertEqual(run(outside_register=1), [])
		# a journal on the account by hand: the difference, and the voucher that explains it
		journal = frappe.get_doc({"doctype": "Journal Entry", "company": self.company, "posting_date": DATE, "voucher_type": "Journal Entry", "accounts": [
			{"account": self.liability, "credit_in_account_currency": M, "cost_center": reg.cost_center}, {"account": self.expense, "debit_in_account_currency": M, "cost_center": reg.cost_center}]}).insert().submit()  # fmt: skip
		rows = run(outside_register=1)
		self.assertEqual([(row["voucher_no"], row["amount"]) for row in rows], [(journal.name, M)])
		self.assertEqual(run()[0]["difference"], M)
		frappe.db.set_value("CG Clearing", doc.name, "clearing_amount", 3 * M)
		self.assertEqual({row["voucher_no"]: row["amount"] for row in run(outside_register=1)}, {journal.name: M, doc.payment_entry: -M})

	def test_clearing_figures(self):
		try:
			from otobitz_integration.list_kpi import get_cards
		except ImportError:
			self.skipTest("without otobitz_integration")
		self.clear(self.register(), (self.invoice(4 * M), 4 * M))
		cards = {c["key"]: (c["label"], c["value"]) for c in get_cards("CG Clearing")}
		self.assertEqual([label for label, value in cards.values()], ["Draft", "Pending Approval", "Waiting for Payment", "Posted", "Total Cleared"])
		self.assertTrue(cards["posted"][1] >= 1 and cards["total"][1] >= 4 * M)
