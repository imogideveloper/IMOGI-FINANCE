"""Accrual Management, phase 2 (accrual.py): a bill matched to its accrual, reserved, netted from the budget, cleared with its
invoice and restored with its cancellation. Inside a transaction rolled back: run with nothing committed."""

from unittest.mock import patch

import frappe
from frappe.utils import flt

from imogi_finance import accrual, budget_control
from imogi_finance.imogi_finance.doctype.expense_request.expense_request import make_purchase_invoice
from imogi_finance.tests.test_accrual import DATE, TestAccrual as Phase1

M = 1000000


class TestAccrualClearing(Phase1):
	def setUp(self):
		super().setUp()
		frappe.db.set_value("Company", self.company, "exception_budget_approver_role", None)
		frappe.clear_document_cache("Company", self.company)
		frappe.db.set_single_value("Budget Control Settings", self.switch(), 1)
		frappe.clear_document_cache("Budget Control Settings", "Budget Control Settings")
		self.supplier = frappe.db.get_value("Supplier", {"disabled": 0})

		# (one approver, whatever the site's Approval Settings)
		def start(doc, accounts, amount, applies_to=None):
			doc.update({"status": "Pending Approval", "current_level": 1, "level_1_user": "Administrator"})

		asked = patch("imogi_finance.approval.start", start)
		asked.start()
		self.addCleanup(asked.stop)

	def switch(self):
		from imogi_finance.imogi_finance.doctype.budget_control_settings import budget_control_settings as settings

		field = next(f.fieldname for f in frappe.get_meta("Budget Control Settings").fields if f.fieldtype == "Check" and "expense_request" in f.fieldname)
		self.assertTrue(settings.is_checked)
		return field

	def budget(self, amount, year="2026"):
		doc = frappe.get_doc(
			{"doctype": "Budget", "company": self.company, "budget_against": "Cost Center", "cost_center": self.centers[0], "account": self.expense[0],
				"from_fiscal_year": year, "to_fiscal_year": year, "budget_amount": amount, "applicable_on_booking_actual_expenses": 1,
				"action_if_annual_budget_exceeded": "Stop", "action_if_accumulated_monthly_budget_exceeded": "Ignore"}
		)  # fmt: skip
		doc.flags.imf_budget_source = True
		doc.insert(ignore_mandatory=True)
		return doc.submit()

	def line(self, amount, **values):
		return {"expense_account": self.expense[0], "cost_center": self.centers[0], "amount": amount, "is_accrual": 1, "accrual_type": self.kind.name,
			"service_reference": "PLN-10001", "service_period": "2026-12-09", **values}  # fmt: skip

	def request(self, *lines, submit=True, approve=True):
		doc = frappe.get_doc(
			{"doctype": "Expense Request", "company": self.company, "supplier": self.supplier, "request_date": DATE, "supplier_invoice_no": frappe.generate_hash(length=8),
				"supplier_invoice_date": DATE, "items": list(lines)}
		).insert(ignore_mandatory=True)  # fmt: skip
		if submit:
			doc.submit()
			if approve:
				doc.db_set({"status": "Approved", "current_level": 0})
		return doc

	def invoice(self, request=None, *lines, submit=True, **values):
		if request:
			doc = make_purchase_invoice(request.name)
		else:
			doc = frappe.new_doc("Purchase Invoice")
			doc.update({"company": self.company, "supplier": self.supplier, "bill_no": frappe.generate_hash(length=8), "bill_date": DATE})
			for row in lines:
				amount = row.pop("amount")
				doc.append("items", {"item_name": "Power", "qty": 1, "uom": "Nos", "conversion_factor": 1, "rate": amount, **row})
		doc.update({"set_posting_time": 1, "posting_date": DATE, "due_date": DATE, "custom_otobitz_branch": frappe.db.get_value("Branch", {}), **values})
		doc.flags.dont_auto_add_taxes = True
		doc.insert(ignore_mandatory=True)
		if submit:
			doc.submit()
		return doc

	def balance(self, account):
		return flt(
			frappe.db.sql("select sum(debit) - sum(credit) from `tabGL Entry` where account = %s and is_cancelled = 0", account)[0][0], 2
		)

	def left(self, register):
		return tuple(frappe.db.get_value("Accrual Register", register.name, ["status", "outstanding_accrual"]))

	def refused(self, call, error=frappe.ValidationError, words=None):
		"""refused, and nothing of it left behind"""
		before = (frappe.db.count("Journal Entry"), frappe.db.count("Accrual Allocation"), self.balance(self.expense[0]))
		frappe.db.savepoint("refused")
		with self.assertRaises(error) as caught:
			call()
		frappe.db.rollback(save_point="refused")
		if words:
			self.assertIn(words, str(caught.exception))
		self.assertEqual((frappe.db.count("Journal Entry"), frappe.db.count("Accrual Allocation"), self.balance(self.expense[0])), before)

	# ---- looked up from the items (plan-accrual-tabel.md)

	def look(self, *lines, find_new=1, **values):
		"""the form's items as typed, looked up: [(accrual, type, reference, period, status, variance, how many to choose from, hint)]"""
		doc = frappe.get_doc({"doctype": "Expense Request", "company": self.company, "supplier": self.supplier, "request_date": DATE, **values})
		for index, row in enumerate(lines):
			amount = row.pop("amount", 5 * M)
			doc.append("items", {"name": f"new-{index}", "expense_account": self.expense[0], "cost_center": self.centers[0], "amount": amount, "net_amount": amount, **row})
		doc.name, doc.__dict__["__islocal"] = "new-expense-request-1", 1
		found = accrual.suggest(frappe.as_json(doc.as_dict()), find_new=find_new)
		return [found[f"new-{index}"] for index in range(len(lines))]

	def test_one_open_is_filled_in(self):
		mine = self.register()
		self.register(cost_center=self.centers[1])
		row = self.look({"amount": 6 * M})[0]
		self.assertEqual((row["is_accrual"], row["accrual_register"], row["accrual_type"], row["service_reference"], str(row["service_period"])), (1, mine.name, self.kind.name, "PLN-10001", "2026-12-01"))
		self.assertEqual((row["accrual_matching"], row["accrual_variance"], [c["name"] for c in row["choices"]]), ("Matched", M, [mine.name]))
		# only when the form asks for it; not one said not to be, or deferred
		self.assertFalse(self.look({}, find_new=0)[0]["is_accrual"])
		self.assertFalse(self.look({"accrual_skipped": 1})[0]["is_accrual"])
		self.assertFalse(self.look({"is_deferred": 1})[0]["is_accrual"])
		# one accrual, two lines: the first's
		self.assertEqual([r["is_accrual"] for r in self.look({}, {})], [1, 0])

	def test_several_open_are_chosen_from(self):
		self.register(service_period="2026-11-01", posting_date="2026-11-30")
		december = self.register()
		row = self.look({})[0]
		self.assertEqual((row["is_accrual"], row["accrual_type"], row["service_reference"], row["service_period"], row["accrual_matching"]), (1, self.kind.name, "PLN-10001", None, "Review Required"))
		self.assertEqual(len(row["choices"]), 2)
		chosen = next(c for c in row["choices"] if c["name"] == december.name)
		row = self.look({"is_accrual": 1, "accrual_register": chosen["name"], **{f: chosen[f] for f in ("accrual_type", "service_reference", "service_period")}}, find_new=0)[0]
		self.assertEqual((row["accrual_register"], row["accrual_matching"]), (december.name, "Matched"))

	def test_a_bill_settles_the_adjusted_estimate(self):
		register = self.register()
		request = self.request(self.line(6 * M))
		accrual.adjust(register.name, "Increase", M, DATE, "tarif naik")
		invoice = self.invoice(request)
		self.assertEqual((self.left(register), invoice.items[0].accrual_amount, invoice.items[0].accrual_variance), (("Cleared", 0), 6 * M, 0))
		self.assertEqual((self.balance(self.expense[0]), self.balance(self.liability[0])), (6 * M, 0))

	def test_matched_without_the_month(self):
		self.kind.update({"service_period_required": 0}).save()
		bare = self.register(service_period=None)
		row = self.look({})[0]
		self.assertEqual((row["accrual_register"], row["service_period"], row["accrual_matching"]), (bare.name, None, "Matched"))
		invoice = self.invoice(self.request(self.line(6 * M, service_period=None)))
		self.assertEqual((self.left(bare), invoice.items[0].accrual_register), (("Cleared", 0), bare.name))
		# one of a month found by a bill that does not say it; several: chosen
		monthly = self.register()
		self.assertEqual(self.look({"is_accrual": 1, "accrual_type": self.kind.name, "service_reference": "PLN-10001"}, find_new=0)[0]["accrual_register"], monthly.name)
		self.register(service_period="2026-11-01", posting_date="2026-11-30")
		self.assertEqual(self.look({"is_accrual": 1, "accrual_type": self.kind.name, "service_reference": "PLN-10001"}, find_new=0)[0]["accrual_matching"], "Review Required")

	def test_none_open_is_a_plain_expense(self):
		row = self.look({})[0]
		self.assertEqual((row["is_accrual"], row["choices"]), (0, []))
		self.assertIn("Test Power", row["hint"])
		# (reserved by another request: not offered)
		self.register()
		self.request(self.line(5 * M))
		self.assertEqual(self.look({})[0]["choices"], [])
		frappe.db.set_value("Accrual Settings", {"company": self.company}, "match_bills", 0)
		self.assertEqual((self.look({})[0]["choices"], self.look({})[0]["hint"]), ([], None))

	# ---- matching

	def test_matched_by_what_it_is(self):
		mine = self.register()
		self.register(service_reference="PLN-10002", amount=5 * M)
		self.register(cost_center=self.centers[1], amount=5 * M)
		doc = self.request(self.line(5350000), submit=False)
		row = doc.items[0]
		self.assertEqual((row.accrual_matching, row.accrual_register, row.realization), ("Matched", mine.name, "Final"))
		self.assertEqual((row.accrual_outstanding, row.accrual_amount, row.accrual_variance), (5 * M, 5 * M, 350000))

	def test_held_without_a_match(self):
		self.register()
		for values in ({"service_reference": "PLN-9"}, {"service_period": "2026-11-01"}, {"service_reference": ""}, {"cost_center": self.centers[1]}):
			with self.subTest(values):
				doc = self.request(self.line(5 * M, **values), submit=False)
				self.assertEqual((doc.items[0].accrual_matching, doc.items[0].accrual_amount), ("Review Required", 0))
				self.refused(doc.submit)

	def test_several_accounting_chooses(self):
		self.register(amount=2 * M)
		second = self.register(amount=3 * M, duplicate_reason="tambahan")
		doc = self.request(self.line(3 * M), submit=False)
		self.assertEqual((doc.items[0].accrual_matching, doc.items[0].accrual_register), ("Review Required", None))
		self.refused(doc.submit)
		doc.reload()
		roles = frappe.get_roles
		frappe.get_roles = lambda *a: ["Employee"]
		self.addCleanup(setattr, frappe, "get_roles", roles)
		doc.items[0].accrual_register = second.name
		doc.save()
		self.assertEqual(doc.items[0].accrual_matching, "Review Required")
		frappe.get_roles = lambda *a: ["Accounts User"]
		doc.items[0].accrual_register = second.name
		doc.save()
		self.assertEqual((doc.items[0].accrual_matching, doc.items[0].accrual_matched_by), ("Matched", "Manual"))
		# kept when someone else saves it, not when its identity changes
		frappe.get_roles = lambda *a: ["Employee"]
		doc.save()
		self.assertEqual((doc.items[0].accrual_matching, doc.items[0].accrual_register), ("Matched", second.name))
		doc.items[0].service_period = "2026-11-01"
		doc.save()
		self.assertEqual(doc.items[0].accrual_matching, "Review Required")

	def test_what_the_form_sends_decides_nothing(self):
		self.register()
		doc = self.request(self.line(9 * M, accrual_amount=9 * M, accrual_matching="Matched", accrual_outstanding=99 * M), submit=False)
		self.assertEqual(doc.items[0].accrual_amount, 5 * M)
		plain = self.request({"expense_account": self.expense[0], "cost_center": self.centers[0], "amount": M, "accrual_amount": M, "accrual_matching": "Matched"}, submit=False)
		self.assertEqual((plain.items[0].accrual_amount, budget_control.lines_of(plain)), (0, {(self.expense[0], self.centers[0]): M}))

	# ---- the request: reserved, and its budget

	def test_reserved_once(self):
		doc = self.register()
		first = self.request(self.line(5 * M))
		self.assertEqual(self.left(doc), ("Open", 5 * M))
		second = self.request(self.line(5 * M), submit=False)
		self.refused(second.submit)
		first.reload()
		first.cancel()
		second.reload()
		second.submit()
		self.assertEqual(second.docstatus, 1)

	def test_a_rejection_frees_it(self):
		self.register()
		first = self.request(self.line(5 * M), approve=False)
		first.reject("wrong bill")
		self.assertEqual(self.request(self.line(5 * M)).docstatus, 1)

	def test_budget_counts_what_is_above_it(self):
		self.budget(10 * M)
		self.register(amount=10 * M)
		self.refused(self.request(self.line(10 * M, is_accrual=0), submit=False).submit, words="udget")
		self.refused(self.request(self.line(10500000), submit=False).submit, words="udget")
		doc = self.request(self.line(10 * M))
		self.assertEqual(budget_control.lines_of(doc), {})
		# another request while it waits for its invoice: the budget is used once, not twice
		budget = budget_control.budgets_for(self.company, self.centers[0], self.expense[0], DATE)[0]
		used = budget_control.usage(budget)
		self.assertEqual((used.actual, used.requests), (10 * M, 0))
		self.assertEqual(budget_control.reserved_on(budget, DATE), 0)

	def test_budget_of_a_plain_request_as_before(self):
		self.budget(10 * M)
		doc = self.request(self.line(4 * M, is_accrual=0))
		budget = budget_control.budgets_for(self.company, self.centers[0], self.expense[0], DATE)[0]
		self.assertEqual((budget_control.usage(budget).requests, budget_control.reserved_on(budget, DATE)), (4 * M, 4 * M))
		self.assertEqual(budget_control.status(doc)[0]["remaining"], 6 * M)
		self.refused(self.request(self.line(7 * M, is_accrual=0), submit=False).submit, words="udget")

	# ---- the invoice: cleared

	def test_from_request_to_invoice_and_back(self):
		self.budget(20 * M)
		register = self.register()
		request = self.request(self.line(5350000))
		invoice = self.invoice(request)
		self.assertEqual(self.left(register), ("Cleared", 0))
		self.assertEqual((self.balance(self.expense[0]), self.balance(self.liability[0])), (5350000, 0))
		journal = frappe.get_doc("Journal Entry", invoice.accrual_journal)
		self.assertEqual((str(journal.posting_date), journal.total_debit, journal.accrual_register), (DATE, 5 * M, register.name))
		self.assertEqual([(r.account, r.cost_center, r.debit, r.credit) for r in journal.accounts],
			[(self.liability[0], self.centers[0], 5 * M, 0), (self.expense[0], self.centers[0], 0, 5 * M)])  # fmt: skip
		self.assertEqual([(r.status, r.variance) for r in accrual.history(register.name)], [("Used", 350000), ("Active", 350000)])
		self.assertEqual(self.report()[0]["status"], "Matched")
		with self.assertRaises(frappe.LinkExistsError):
			frappe.get_doc("Journal Entry", journal.name).cancel()
		invoice.reload()
		invoice.cancel()
		self.assertEqual(self.left(register), ("Open", 5 * M))
		self.assertEqual((self.balance(self.expense[0]), self.balance(self.liability[0])), (5 * M, -5 * M))
		self.assertEqual(frappe.db.get_value("Journal Entry", journal.name, "docstatus"), 2)
		self.assertEqual([r.status for r in accrual.history(register.name)], ["Reserved", "Cancelled"])
		self.assertEqual(frappe.db.get_value("Expense Request", request.name, "status"), "Approved")
		# invoiced again
		self.invoice(request)
		self.assertEqual((self.left(register), self.report()[0]["difference"]), (("Cleared", 0), 0))

	def test_less_than_estimated_clears_it_all(self):
		register = self.register()
		self.invoice(None, self.line(4800000))
		self.assertEqual(self.left(register), ("Cleared", 0))
		self.assertEqual((self.balance(self.expense[0]), self.balance(self.liability[0])), (4800000, 0))

	def test_partial_then_final(self):
		register = self.register()
		self.invoice(None, self.line(2 * M, realization="Partial"))
		self.assertEqual(self.left(register), ("Partially Settled", 3 * M))
		self.invoice(None, self.line(3100000))
		self.assertEqual(self.left(register), ("Cleared", 0))
		self.assertEqual((self.balance(self.expense[0]), self.balance(self.liability[0])), (5100000, 0))
		self.refused(self.invoice(None, self.line(M), submit=False).submit)

	def test_two_accruals_of_one_journal_in_one_invoice(self):
		journal = self.journal((self.centers[0], 5 * M), (self.centers[1], 3 * M))
		one, two = self.from_line(journal, 0), self.from_line(journal, 1, service_reference="PLN-10002")
		self.invoice(None, self.line(5 * M), self.line(3 * M, cost_center=self.centers[1], service_reference="PLN-10002"))
		self.assertEqual((self.left(one), self.left(two)), (("Cleared", 0), ("Cleared", 0)))
		self.assertEqual((self.balance(self.expense[0]), self.balance(self.liability[0]), self.report()[0]["difference"]), (8 * M, 0, 0))

	def test_tight_budget_both_ways(self):
		self.budget(10 * M)
		register = self.register()
		invoice = self.invoice(None, self.line(9900000))
		invoice.reload()
		invoice.cancel()
		self.assertEqual(self.left(register), ("Open", 5 * M))
		self.refused(self.invoice(None, self.line(12 * M), submit=False).submit, words="udget")

	def test_next_fiscal_year(self):
		if not frappe.db.exists("Fiscal Year", {"year_start_date": "2027-01-01"}):
			frappe.get_doc({"doctype": "Fiscal Year", "year": "2027", "year_start_date": "2027-01-01", "year_end_date": "2027-12-31"}).insert()
		self.budget(6 * M, frappe.db.get_value("Fiscal Year", {"year_start_date": "2027-01-01"}))
		register = self.register()
		self.invoice(None, self.line(5350000), posting_date="2027-01-10", due_date="2027-01-10")
		of = lambda year: flt(frappe.db.sql("select sum(debit) - sum(credit) from `tabGL Entry` where account = %s and year(posting_date) = %s", (self.expense[0], year))[0][0])
		self.assertEqual((self.left(register), of(2026), of(2027)), (("Cleared", 0), 5 * M, 350000))

	def test_a_failure_leaves_nothing(self):
		register = self.register()
		invoice = self.invoice(None, self.line(5 * M), submit=False)
		invoice.make_gl_entries = lambda *a, **k: frappe.throw("ledger refused")
		self.refused(invoice.submit, words="ledger refused")
		self.assertEqual(self.left(register), ("Open", 5 * M))
		self.refused(self.invoice(None, self.line(5 * M), submit=False, posting_date="2026-12-01", due_date="2026-12-01", bill_date="2026-12-01").submit, words="before")

	def test_the_request_is_followed(self):
		self.register()
		request = self.request(self.line(5 * M))
		invoice = self.invoice(request, submit=False)
		invoice.items[0].is_accrual = 0
		invoice.save()
		self.refused(invoice.submit, words="tick Accrual")

	def test_a_bill_changed_from_the_request(self):
		register = self.register()
		invoice = self.invoice(self.request(self.line(5 * M)), submit=False)
		invoice.items[0].rate = 5200000
		invoice.save()
		self.assertEqual(invoice.items[0].accrual_variance, 200000)
		invoice.submit()
		self.assertEqual(self.left(register), ("Cleared", 0))

	def test_far_from_its_estimate(self):
		self.kind.variance_threshold = 10
		self.kind.save()
		self.register()
		invoice = self.invoice(None, self.line(6 * M), submit=False)
		self.assertIn("10", invoice.items[0].accrual_note)
		roles = frappe.get_roles
		self.addCleanup(setattr, frappe, "get_roles", roles)
		frappe.get_roles = lambda *a: ["Accounts User"]
		self.refused(invoice.submit, words="Accounts Manager")
		frappe.get_roles = roles
		invoice.reload()
		invoice.submit()
		self.assertEqual(invoice.docstatus, 1)

	def test_taxes_are_not_a_variance(self):
		register = self.register()
		tax = frappe.db.get_value("Account", {"company": self.company, "account_type": "Tax", "is_group": 0, "disabled": 0})
		invoice = self.invoice(None, self.line(5 * M), submit=False)
		invoice.append("taxes", {"charge_type": "On Net Total", "account_head": tax, "rate": 11, "description": "PPN", "category": "Total", "add_deduct_tax": "Add", "cost_center": self.centers[0]})
		invoice.save()
		invoice.submit()
		self.assertEqual((invoice.grand_total, invoice.items[0].accrual_variance, self.left(register)), (5550000, 0, ("Cleared", 0)))

	def test_reversed_by_hand_is_not_cleared_again(self):
		from erpnext.accounts.doctype.journal_entry.journal_entry import make_reverse_journal_entry

		back = make_reverse_journal_entry(self.register().journal_entry)
		back.posting_date = DATE
		back.insert()
		back.submit()
		self.refused(self.invoice(None, self.line(5 * M), submit=False).submit)

	def test_payment_clears_nothing_more(self):
		from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

		self.register()
		invoice = self.invoice(None, self.line(5 * M))
		before = frappe.db.count("Accrual Allocation")
		payment = get_payment_entry("Purchase Invoice", invoice.name)
		payment.update({"reference_no": "x", "reference_date": DATE, "posting_date": DATE, "paid_from": payment.paid_from or frappe.db.get_value("Account", {"company": self.company, "account_type": "Bank", "is_group": 0})})
		payment.insert(ignore_mandatory=True)
		payment.submit()
		self.assertEqual((frappe.db.count("Accrual Allocation"), self.balance(self.liability[0])), (before, 0))

	def test_off_bills_as_any_other(self):
		self.register()
		frappe.db.set_value("Accrual Settings", self.company, "enabled", 0)
		invoice = self.invoice(None, self.line(5 * M))
		self.assertEqual((invoice.items[0].is_accrual, invoice.accrual_journal, self.balance(self.expense[0])), (0, None, 10 * M))

	def test_a_plain_invoice_is_untouched(self):
		self.register()
		invoice = self.invoice(None, self.line(5 * M, is_accrual=0))
		self.assertEqual((invoice.accrual_journal, frappe.db.count("Accrual Allocation", {"reference_name": invoice.name})), (None, 0))


# (phase 1's own tests run from their file)
for name in [n for n in dir(Phase1) if n.startswith("test_")]:
	setattr(TestAccrualClearing, name, None)
del Phase1
