"""Accrual Management, phase 1 (accrual.py): recognition, registering a posted journal, balance and status, reconciliation.
Everything inside a transaction rolled back: run with nothing committed."""

import base64
import re
import unittest
from io import BytesIO

import frappe
from frappe.utils import flt
from openpyxl import load_workbook

from imogi_finance import accrual, accrual_upload
from imogi_finance.imogi_finance.report.accrual_aging.accrual_aging import execute as aging
from imogi_finance.imogi_finance.report.accrual_reconciliation.accrual_reconciliation import execute

DATE = "2026-12-29"


class TestAccrual(unittest.TestCase):
	def setUp(self):
		self.addCleanup(frappe.db.rollback)
		self.addCleanup(frappe.set_user, "Administrator")
		self.company = frappe.db.get_single_value("Global Defaults", "default_company")
		account = lambda root: frappe.get_all(
			"Account",
			{"company": self.company, "root_type": root, "is_group": 0, "disabled": 0, "account_type": ["in", ["", "Expense Account", "Current Liability"]],
				"name": ["not in", frappe.get_all("GL Entry", {"company": self.company}, pluck="account", distinct=True) or [""]]},
			pluck="name", limit=2, order_by="name",
		)  # fmt: skip
		self.expense, self.liability = account("Expense"), account("Liability")
		self.centers = frappe.get_all("Cost Center", {"company": self.company, "is_group": 0, "disabled": 0}, pluck="name", limit=2, order_by="name")
		if len(self.expense) < 1 or len(self.liability) < 2 or len(self.centers) < 2:
			self.skipTest("master data missing")
		frappe.db.delete("Accrual Settings", {"company": self.company})
		frappe.get_doc({"doctype": "Accrual Settings", "company": self.company, "enabled": 1}).insert()
		self.kind = self.type("Test Power")

	def type(self, name, **values):
		return frappe.get_doc(
			{"doctype": "Accrual Type", "type_name": name, "company": self.company, "expense_account": self.expense[0],
				"accrued_account": self.liability[0], "service_reference_required": 1, **values}
		).insert()  # fmt: skip

	def register(self, submit=True, **values):
		doc = frappe.get_doc(
			{"doctype": "Accrual Register", "accrual_type": self.kind.name, "company": self.company, "posting_date": DATE, "method": accrual.NEW,
				"service_period": "2026-12-17", "service_reference": "PLN-10001", "cost_center": self.centers[0], "amount": 5000000, **values}
		).insert()  # fmt: skip
		return doc.submit() if submit else doc

	def journal(self, *lines, account=None):
		"""one journal accruing several cost centers against one liability line"""
		doc = frappe.get_doc({"doctype": "Journal Entry", "company": self.company, "posting_date": DATE, "voucher_type": "Journal Entry"})
		for center, amount in lines:
			doc.append("accounts", {"account": self.expense[0], "cost_center": center, "debit_in_account_currency": amount})
		total = sum(amount for center, amount in lines)
		doc.append("accounts", {"account": account or self.liability[0], "cost_center": lines[0][0], "credit_in_account_currency": total})
		doc.insert()
		doc.submit()
		return doc

	def from_line(self, journal, index=0, **values):
		return self.register(method=accrual.EXISTING, journal_entry=journal.name, journal_entry_row=journal.accounts[index].name, amount=0, **values)

	def allocate(self, register, amount, kind="Clearing", status="Active", journal=None):
		doc = frappe.get_doc(
			{"doctype": "Accrual Allocation", "accrual_register": register.name, "company": self.company, "allocation_type": kind,
				"status": status, "allocated_amount": amount, "posting_date": DATE, "journal_entry": journal}
		).insert(ignore_permissions=True)  # fmt: skip
		return doc, accrual.refresh_balance(register.name)

	def report(self, account=None):
		rows = execute({"company": self.company, "as_of_date": DATE, "accrued_account": account or self.liability[0], "outside_register": 1})[1]
		# (what is under it by type: test_reconciliation_by_type)
		return rows[0], [row for row in rows[1:] if not row.get("accrual_type")]

	def test_new_accrual_books_its_journal(self):
		doc = self.register()
		self.assertEqual((doc.status, doc.outstanding_accrual, str(doc.service_period)), ("Open", 5000000, "2026-12-01"))
		journal = frappe.get_doc("Journal Entry", doc.journal_entry)
		self.assertEqual((journal.docstatus, journal.accrual_register), (1, doc.name))
		self.assertEqual(
			[(r.account, r.cost_center, r.debit, r.credit) for r in journal.accounts],
			[(self.expense[0], self.centers[0], 5000000, 0), (self.liability[0], self.centers[0], 0, 5000000)],
		)
		top, rest = self.report()
		self.assertEqual((top["outstanding"], top["ledger"], top["difference"], top["status"], rest), (5000000, 5000000, 0, "Matched", []))

	def test_cancel_takes_its_journal_along(self):
		doc = self.register()
		doc.cancel()
		self.assertEqual((doc.status, frappe.db.get_value("Journal Entry", doc.journal_entry, "docstatus")), ("Cancelled", 2))
		self.assertEqual(self.report()[0]["ledger"], 0)

	def test_its_journal_is_not_cancelled_alone(self):
		doc = self.register()
		with self.assertRaises(frappe.LinkExistsError):
			frappe.get_doc("Journal Entry", doc.journal_entry).cancel()

	def test_registers_each_line_of_a_posted_journal(self):
		journal = self.journal((self.centers[0], 5000000), (self.centers[1], 3000000))
		before = frappe.db.count("Journal Entry")
		lines = accrual.unregistered_lines(self.kind.name)
		self.assertEqual({r.row_name for r in lines}, {journal.accounts[0].name, journal.accounts[1].name})
		one = self.from_line(journal, 0)
		two = self.from_line(journal, 1, service_reference="PLN-10002")
		self.assertEqual([(d.amount, d.cost_center) for d in (one, two)], [(5000000, self.centers[0]), (3000000, self.centers[1])])
		self.assertEqual(frappe.db.count("Journal Entry"), before)
		self.assertEqual(accrual.unregistered_lines(self.kind.name), [])
		top, rest = self.report()
		self.assertEqual((top["outstanding"], top["outside"], top["difference"], rest), (8000000, 0, 0, []))
		# cancelled: the journal stays, its line can be registered again
		one.cancel()
		self.assertEqual(frappe.db.get_value("Journal Entry", journal.name, "docstatus"), 1)
		self.assertEqual(len(accrual.unregistered_lines(self.kind.name)), 1)

	def test_a_line_only_once(self):
		journal = self.journal((self.centers[0], 5000000))
		self.from_line(journal)
		with self.assertRaises(frappe.ValidationError):
			self.from_line(journal, service_reference="PLN-9")

	def test_not_above_the_line_nor_reversed_nor_another_account(self):
		journal = self.journal((self.centers[0], 5000000))
		with self.assertRaises(frappe.ValidationError):
			self.register(method=accrual.EXISTING, journal_entry=journal.name, journal_entry_row=journal.accounts[0].name, amount=6000000)
		with self.assertRaises(frappe.ValidationError):
			self.from_line(self.journal((self.centers[0], 100), account=self.liability[1]))
		from erpnext.accounts.doctype.journal_entry.journal_entry import make_reverse_journal_entry

		back = make_reverse_journal_entry(journal.name)
		back.posting_date = DATE
		back.insert()
		back.submit()
		self.assertEqual(accrual.unregistered_lines(self.kind.name), [])
		with self.assertRaises(frappe.ValidationError):
			self.from_line(journal)

	def test_needs_its_identity(self):
		for wrong in ({"service_reference": " "}, {"amount": 0}, {"service_period": "2027-01-05"}, {"accrued_account": self.expense[0]}):
			with self.subTest(wrong), self.assertRaises(frappe.ValidationError):
				self.register(submit=False, **wrong)

	def test_turned_off(self):
		frappe.db.set_value("Accrual Settings", self.company, "enabled", 0)
		with self.assertRaises(frappe.ValidationError):
			self.register(submit=False)

	def test_balance_and_status(self):
		doc = self.register()
		self.assertEqual(self.allocate(doc, 2000000, status="Reserved")[1]["status"], "Open")
		self.assertEqual(self.allocate(doc, 2000000)[1]["outstanding_accrual"], 3000000)
		self.assertEqual(self.allocate(doc, 1000000, "Release")[1]["status"], "Partially Settled")
		self.assertEqual(self.allocate(doc, 2000000, "Direct Clearing")[1]["status"], "Closed")
		with self.assertRaises(frappe.ValidationError):
			self.allocate(doc, 1)
		self.assertEqual(accrual.status_of(1, 5, 5, 0), "Cleared")
		self.assertEqual(accrual.status_of(1, 5, 0, 5), "Released")

	def test_not_cancelled_while_in_use(self):
		doc = self.register()
		self.allocate(doc, 1000000, status="Reserved")
		with self.assertRaises(frappe.ValidationError):
			doc.cancel()

	def test_reconciliation_tells_them_apart(self):
		doc = self.register()
		other = self.journal((self.centers[1], 700000))
		top, rest = self.report()
		self.assertEqual((top["ledger"], top["outside"], top["difference"], top["status"]), (5700000, 700000, 0, "Matched"))
		self.assertEqual([(r["voucher_no"], r["outside"]) for r in rest], [(other.name, 700000)])
		# settled in the register without a journal in the ledger: a difference
		self.allocate(doc, 1000000)
		top, rest = self.report()
		self.assertEqual((top["outstanding"], top["difference"], top["status"]), (4000000, 1000000, "Unmatched"))

	def test_reconciliation_by_type(self):
		water = self.type("Test Water")
		self.register()
		self.register(accrual_type=water.name, amount=2000000)
		self.register(accrual_type=water.name, amount=1000000, service_reference="PAM-2")
		self.journal((self.centers[1], 700000))
		filters = {"company": self.company, "as_of_date": DATE, "accrued_account": self.liability[0]}
		columns, rows, message, chart, summary = execute(filters)
		self.assertEqual([(r["label"], r["count"], r["outstanding"]) for r in rows], [(self.liability[0], 3, 8000000), ("Test Power", 1, 5000000), ("Test Water", 2, 3000000)])
		self.assertEqual([card["value"] for card in summary], [8700000, 8000000, 700000, 0])
		self.assertEqual(len(execute({**filters, "outside_register": 1})[1]), 4)

	# ---- as the reference site's (plan-accrual-samain-acuan.md)

	def test_the_same_twice_needs_a_reason(self):
		self.register()
		with self.assertRaises(frappe.ValidationError):
			self.register(submit=False)
		self.register(submit=False, service_period="2026-11-01")
		self.assertEqual(self.register(duplicate_reason="tambahan estimasi").status, "Open")

	def test_supplier_and_release_of_its_type(self):
		supplier = frappe.db.get_value("Supplier", {"disabled": 0})
		self.kind.update({"supplier_required": 1, "allow_release": 0}).save()
		with self.assertRaises(frappe.MandatoryError):
			self.register(submit=False)
		doc = self.register(supplier=supplier)
		with self.assertRaises(frappe.ValidationError):
			accrual.check_release_allowed(self.company, self.kind.name)
		line = frappe._dict(accrual_type=self.kind.name, cost_center=doc.cost_center, service_period=doc.service_period, service_reference=doc.service_reference)
		bill = lambda of: accrual.candidates(frappe._dict(doctype="Expense Request", company=self.company, supplier=of), line, {})
		self.assertEqual([[r.name for r in bill(of)] for of in (supplier, "Another")], [[doc.name], []])

	def test_the_month_only_when_its_type_asks_for_it(self):
		with self.assertRaises(frappe.MandatoryError):
			self.register(submit=False, service_period=None)
		self.kind.update({"service_period_required": 0}).save()
		doc = self.register(service_period=None)
		self.assertEqual((doc.status, doc.service_period), ("Open", None))
		self.assertTrue(frappe.db.get_value("Journal Entry", doc.journal_entry, "user_remark").endswith("Test Power, PLN-10001"))
		# the same again while it is open: a reason; another month told, or settled: none needed
		with self.assertRaises(frappe.ValidationError):
			self.register(submit=False, service_period=None)
		self.register(submit=False)
		self.allocate(doc, 5000000)
		self.assertEqual(self.register(service_period=None).status, "Open")
		row = next(r for r in aging({"company": self.company, "as_of_date": DATE, "accrual_type": self.kind.name, "based_on": "Service Month"})[1])
		self.assertEqual((row["month"], row["days"]), (None, 0))

	# ---- the estimate corrected (plan-accrual-adjustment.md)

	def adjust(self, register, direction, amount, date=DATE, reason="tarif naik"):
		journal = accrual.adjust(register.name, direction, amount, date, reason)
		register.reload()
		return journal, (register.status, register.adjustment_amount, register.outstanding_accrual)

	def test_adjusted_up_and_down(self):
		doc = self.register()
		journal, left = self.adjust(doc, "Increase", 1000000)
		self.assertEqual(left, ("Open", 1000000, 6000000))
		rows = frappe.get_all("GL Entry", {"voucher_no": journal, "is_cancelled": 0}, ["account", "cost_center", "debit", "credit"], order_by="debit desc")
		self.assertEqual([tuple(r.values()) for r in rows], [(self.expense[0], self.centers[0], 1000000, 0), (self.liability[0], self.centers[0], 0, 1000000)])
		self.assertEqual(accrual.unregistered_lines(self.kind.name), [])
		self.assertEqual(self.adjust(doc, "Decrease", 2500000)[1], ("Open", -1500000, 3500000))
		self.assertEqual((doc.amount, self.report()[0]["ledger"], self.report()[0]["outstanding"], self.report()[0]["difference"], self.report()[0]["status"]), (5000000, 3500000, 3500000, 0, "Matched"))
		self.assertEqual([r["outstanding"] for r in aging({"company": self.company, "as_of_date": DATE, "accrual_type": self.kind.name})[1]], [3500000])
		# settled for what it became
		self.allocate(doc, 3500000)
		doc.reload()
		self.assertEqual((doc.status, doc.outstanding_accrual), ("Cleared", 0))

	def test_adjustment_taken_back_with_its_journal(self):
		doc = self.register()
		journal = self.adjust(doc, "Increase", 1000000)[0]
		frappe.get_doc("Journal Entry", journal).cancel()
		doc.reload()
		self.assertEqual((doc.adjustment_amount, doc.outstanding_accrual, self.report()[0]["difference"]), (0, 5000000, 0))
		# used by a bill: it stays
		journal = self.adjust(doc, "Increase", 1000000)[0]
		allocation = self.allocate(doc, 5500000)[0]
		frappe.db.savepoint("used")
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc("Journal Entry", journal).cancel()
		frappe.db.rollback(save_point="used")
		# the accrual cancelled: its journals with it
		allocation.update({"status": "Cancelled"}).save(ignore_permissions=True)
		accrual.refresh_balance(doc.name)
		doc.reload()
		doc.cancel()
		self.assertEqual((doc.status, frappe.db.get_value("Journal Entry", journal, "docstatus"), self.report()[0]["ledger"]), ("Cancelled", 2, 0))

	def test_adjustments_refused(self):
		doc = self.register()
		refused = [("Increase", 0), ("Decrease", 5000000), ("Decrease", 6000000), ("Increase", 1, "2026-12-01"), ("Increase", 1, DATE, " "), ("Sideways", 1)]
		self.allocate(doc, 1000000, status="Reserved")
		for values in [*refused, ("Decrease", 4500000)]:
			with self.subTest(values), self.assertRaises(frappe.ValidationError):
				self.adjust(doc, *values)
		self.assertEqual(self.adjust(doc, "Decrease", 4000000)[1], ("Open", -4000000, 1000000))
		user = frappe.get_doc({"doctype": "User", "email": "accrual-user@example.com", "first_name": "Accrual", "send_welcome_email": 0, "roles": [{"role": "Accounts User"}]}).insert(ignore_permissions=True)
		frappe.set_user(user.name)
		with self.assertRaises(frappe.PermissionError):
			accrual.adjust(doc.name, "Increase", 1, DATE, "x")

	def test_from_a_day_to_a_day(self):
		dates = lambda doc: (str(doc.service_from), str(doc.service_to), str(doc.service_period))
		self.assertEqual(dates(self.register()), ("2026-12-01", "2026-12-31", "2026-12-01"))
		# over two months: the month it ended in
		doc = self.register(submit=False, service_period=None, service_from="2026-10-16", service_to="2026-11-15")
		self.assertEqual(dates(doc), ("2026-10-16", "2026-11-15", "2026-11-01"))
		doc.service_to = None
		self.assertEqual(dates(doc.save()), ("2026-10-16", "2026-10-31", "2026-10-01"))
		doc.service_to = "2026-10-01"
		with self.assertRaises(frappe.ValidationError):
			doc.save()
		# taken out again: missing, though its month was known
		doc.reload()
		doc.update({"service_from": None, "service_to": None})
		with self.assertRaises(frappe.MandatoryError):
			doc.save()

	def branch(self):
		found = frappe.db.sql(
			"""select b.name, b.cost_center from tabBranch b join `tabCost Center` c on c.name = b.cost_center
			where c.company = %s and c.is_group = 0 and c.custom_branch_name = b.name order by b.name limit 2""",
			self.company,
		) if frappe.get_meta("Branch").has_field("cost_center") and frappe.get_meta("Cost Center").has_field("custom_branch_name") else ()  # fmt: skip
		if len(found) < 2:
			self.skipTest("no branch with a cost center")
		return found

	def test_branch_and_service_name(self):
		(one, center), (two, other) = self.branch()
		doc = self.register(cost_center=None, branch=one, supplier=None)
		self.assertEqual((doc.cost_center, doc.branch, doc.service_name), (center, one, f"Test Power {one}"))
		# (its cost center decides)
		self.assertEqual(self.register(cost_center=other, branch=one).branch, two)
		self.assertEqual(accrual.counterpart(branch=one), {"cost_center": center})
		self.assertEqual(accrual.counterpart(cost_center=other), {"branch": two})
		self.register(cost_center=center, service_period="2026-11-01", posting_date="2026-11-30", amount=1)
		last = [row for row in accrual.services(self.company) if row.accrual_type == self.kind.name and row.cost_center == center]
		self.assertEqual([(row.service_name, row.amount) for row in last], [(doc.service_name, 5000000)])

	# ---- the Excel file

	def file(self, *rows, start_from=accrual_upload.PREVIOUS, month="2026-12-01"):
		"""the template, `rows` ({column: value}) written over it: (what it came with, the file)"""
		accrual_upload.template(self.company, month, DATE, start_from)
		book = load_workbook(BytesIO(frappe.response.filecontent))
		sheet, names = book.active, list(accrual_upload.COLUMNS)
		came = [dict(zip(names, line, strict=True)) for line in sheet.iter_rows(min_row=2, values_only=True) if any(line)]
		for index, row in enumerate(rows, 2):
			for name, value in row.items():
				sheet.cell(index, names.index(name) + 1, value)
		out = BytesIO()
		book.save(out)
		return came, base64.b64encode(out.getvalue()).decode()

	def test_upload_from_what_was_accrued(self):
		old = self.register(service_period="2026-11-01", posting_date="2026-11-30", service_reference="00512")
		mine = lambda rows: [row for row in rows if row["Accrual Type"] == "Test Power"]
		came, content = self.file()
		self.assertEqual([(r["Service Reference"], r["Service Month"], r["Last Amount"], r["Amount"]) for r in mine(came)], [("00512", "12/2026", 5000000, None)])
		at = came.index(mine(came)[0])
		made = accrual_upload.create_drafts(self.company, self.file(*[{}] * at, {"Amount": "Rp 5.250.000"})[1])
		doc = frappe.get_doc("Accrual Register", made[0])
		self.assertEqual((len(made), doc.docstatus, doc.amount, doc.service_reference, doc.cost_center, str(doc.service_period), str(doc.posting_date)), (1, 0, 5250000, "00512", old.cost_center, "2026-12-01", DATE))
		# (this month has it now)
		self.assertEqual(mine(self.file()[0]), [])

	def test_upload_without_a_month(self):
		self.kind.update({"service_period_required": 0}).save()
		old = self.register(service_period=None, posting_date="2026-11-30")
		mine = lambda: [r for r in self.file()[0] if r["Accrual Type"] == "Test Power"]
		self.assertEqual(mine(), [])
		self.allocate(old, 5000000)
		self.assertEqual([r["Service Month"] for r in mine()], [None])
		row = {"Accrual Type": "Test Power", "Cost Center": self.centers[0], "Service Reference": "PLN-7", "Posting Date": DATE, "Amount": 1000}
		made = accrual_upload.create_drafts(self.company, self.file(row, start_from=accrual_upload.EMPTY)[1])
		self.assertIsNone(frappe.db.get_value("Accrual Register", made[0], "service_period"))
		self.kind.update({"service_period_required": 1}).save()
		with self.assertRaises(frappe.ValidationError):
			accrual_upload.create_drafts(self.company, self.file(row, start_from=accrual_upload.EMPTY)[1])

	def test_upload_all_or_nothing(self):
		good = {"Accrual Type": "test power", "Cost Center": self.centers[0], "Service Reference": 512001, "Service Month": "12/2026", "Posting Date": DATE, "Amount": 1000}
		wrong = [{**good, "Accrual Type": "Nope"}, {**good, "Amount": "seribu"}, {**good, "Service Month": "akhir"}, {**good, "Cost Center": None}, good]
		before = frappe.db.count("Accrual Register")
		with self.assertRaises(frappe.ValidationError) as told:
			accrual_upload.create_drafts(self.company, self.file(good, *wrong, start_from=accrual_upload.EMPTY)[1])
		self.assertEqual(sorted({int(n) for n in re.findall(r"Row (\d+):", str(told.exception))}), [3, 4, 5, 6, 7])
		self.assertEqual(frappe.db.count("Accrual Register"), before)
		with self.assertRaises(frappe.ValidationError):
			accrual_upload.create_drafts(self.company, base64.b64encode(b"not excel").decode())
		made = accrual_upload.create_drafts(self.company, self.file(good, start_from=accrual_upload.EMPTY)[1])
		self.assertEqual(frappe.db.get_value("Accrual Register", made[0], "service_reference"), "512001")

	def test_upload_every_branch(self):
		(one, center), other = self.branch()
		rows = [r for r in self.file(start_from=accrual_upload.BRANCHES)[0] if r["Accrual Type"] == "Test Power"]
		self.assertIn((one, center), [(r["Branch"], r["Cost Center"]) for r in rows])

	def test_needs_permission(self):
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			accrual.unregistered_lines(self.kind.name)
