# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""Covers the bug fixed in open_advances.py (see its own module docstring): direction derived from the
signed Payment Ledger Entry instead of party_type alone, and a refund with no reconciled reference kept
as its own negative-outstanding "Refund - Unmatched" row instead of being guessed against an older advance.

Every case here is built the same way ERPNext's own test suite builds it
(erpnext/accounts/doctype/payment_reconciliation/test_payment_reconciliation.py) and, for the
reconciliation case, asserts the SAME before/after Payment Ledger Entry shape that
test_reverse_payment_against_payment_for_supplier asserts - this report's netting is read directly off
that shape, so a test that does not reproduce it would not actually exercise the fix.

Built without importing erpnext's own test-helper modules (test_payment_entry.py / test_purchase_invoice.py
/ erpnext.tests.utils): on THIS site, merely importing them triggers ERPNextTestSuite's module-level
country-fixture bootstrap, which currently fails on an unrelated pre-existing issue (`tabSales Invoice`
exceeds MariaDB's max row size for United Arab Emirates regional fields) - not something this fix touches
or should touch. The same Payment Entry construction is replicated here inline instead, calling the exact
same controller methods (setup_party_account_field/set_missing_values/set_exchange_rate) the helper itself
calls."""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, nowdate


from imogi_finance.imogi_finance.report.open_advances.open_advances import UNMATCHED_LABEL, execute


class TestOpenAdvances(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		# Standard ERPNext test fixtures that ERPNextTestSuite's own (currently broken, see module
		# docstring) bootstrap would otherwise have created - idempotent, harmless master records.
		if not frappe.db.exists("Supplier", "_Test Supplier"):
			frappe.get_doc(
				{"doctype": "Supplier", "supplier_name": "_Test Supplier", "supplier_group": "All Supplier Groups"}
			).insert()
		if not frappe.db.exists("Customer", "_Test Customer"):
			frappe.get_doc(
				{
					"doctype": "Customer",
					"customer_name": "_Test Customer",
					"customer_group": "All Customer Groups",
					"territory": "All Territories",
				}
			).insert()
		if not frappe.db.exists("Item", "_Test Item"):
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": "_Test Item",
					"item_name": "_Test Item",
					"item_group": "Consumable",
					"stock_uom": "Nos",
					"is_stock_item": 0,
					"is_purchase_item": 1,
					"is_sales_item": 1,
				}
			).insert()
		frappe.db.commit()

	def setUp(self):
		self.company = "_Test Company"
		self.cash = "Cash - _TC"
		self.creditors = "Creditors - _TC"
		self.debtors = "Debtors - _TC"
		self.supplier = "_Test Supplier"
		self.customer = "_Test Customer"
		self.from_date = add_days(nowdate(), -1)
		self.to_date = nowdate()

	# -- helpers, built the same way erpnext's own create_payment_entry() test helper builds a Payment
	#    Entry (erpnext/accounts/doctype/payment_entry/test_payment_entry.py), just inlined - see the
	#    module docstring for why it is not imported directly on this site --

	def make_pe(self, payment_type, party_type, party, amount, paid_from, paid_to):
		pe = frappe.new_doc("Payment Entry")
		pe.company = self.company
		pe.payment_type = payment_type
		pe.party_type = party_type
		pe.party = party
		pe.paid_from = paid_from
		pe.paid_to = paid_to
		pe.paid_amount = amount
		pe.setup_party_account_field()
		pe.set_missing_values()
		pe.set_exchange_rate()
		pe.received_amount = pe.paid_amount / pe.target_exchange_rate
		pe.reference_no = "Test-OA"
		pe.reference_date = nowdate()
		pe.save()
		pe.submit()
		return pe

	def make_pi(self, amount):
		pi = frappe.new_doc("Purchase Invoice")
		pi.company = self.company
		pi.supplier = self.supplier
		pi.credit_to = self.creditors
		pi.append(
			"items",
			{
				"item_code": "_Test Item",
				"qty": 1,
				"rate": amount,
				"cost_center": "Main - _TC",
				"expense_account": "Expense Claims - _TC",
			},
		)
		pi.insert()
		pi.submit()
		return pi

	def make_reconciliation(self, party_type, party, receivable_payable_account):
		pr = frappe.new_doc("Payment Reconciliation")
		pr.company = self.company
		pr.party_type = party_type
		pr.party = party
		pr.receivable_payable_account = receivable_payable_account
		pr.from_invoice_date = pr.to_invoice_date = self.from_date
		pr.from_payment_date = pr.to_payment_date = self.to_date
		return pr

	def reconcile(self, pr):
		pr.get_unreconciled_entries()
		invoices = [row.as_dict() for row in pr.invoices]
		payments = [row.as_dict() for row in pr.payments]
		pr.allocate_entries(frappe._dict({"invoices": invoices, "payments": payments}))
		pr.reconcile()

	def run_report(self, **filters):
		filters.setdefault("company", self.company)
		filters.setdefault("from_date", self.from_date)
		filters.setdefault("to_date", self.to_date)
		_, rows, _, _, _ = execute(frappe._dict(filters))
		return rows

	def run_summary(self, **filters):
		filters.setdefault("company", self.company)
		filters.setdefault("from_date", self.from_date)
		filters.setdefault("to_date", self.to_date)
		_, _, _, _, summary = execute(frappe._dict(filters))
		return {row["label"]: row["value"] for row in summary}

	def row_for(self, rows, voucher_no):
		matches = [row for row in rows if row["voucher_no"] == voucher_no]
		self.assertEqual(len(matches), 1, f"expected exactly one row for {voucher_no}, got {len(matches)}")
		return matches[0]

	# -- the original bug: direction/status from party_type alone --

	def test_supplier_advance_is_open(self):
		pe = self.make_pe("Pay", "Supplier", self.supplier, 1000, self.cash, self.creditors)
		row = self.row_for(self.run_report(party_type="Supplier", party=self.supplier), pe.name)
		self.assertEqual(row["direction"], "Paid")
		self.assertEqual(row["status"], "Open")
		self.assertEqual(row["advance"], 1000)
		self.assertEqual(row["outstanding"], 1000)
		self.assertEqual(row["used"], 0)

	def test_customer_advance_is_open(self):
		pe = self.make_pe("Receive", "Customer", self.customer, 700, self.cash, self.debtors)
		row = self.row_for(self.run_report(party_type="Customer", party=self.customer), pe.name)
		self.assertEqual(row["direction"], "Received")
		self.assertEqual(row["status"], "Open")
		self.assertEqual(row["outstanding"], 700)

	def test_supplier_full_refund_unreconciled_is_its_own_negative_row(self):
		"""The bug this report had: a Supplier Receive (refund) was labelled "Paid" and shown as a brand
		new positive advance, because direction came from party_type alone. It must show as "Received"
		(the refund's own direction) with NEGATIVE outstanding, as its own row - never netted by guessing
		which advance it refunds."""
		pe = self.make_pe("Pay", "Supplier", self.supplier, 1000, self.cash, self.creditors)
		refund = self.make_pe("Receive", "Supplier", self.supplier, 1000, self.creditors, self.cash)

		rows = self.run_report(party_type="Supplier", party=self.supplier)
		advance_row = self.row_for(rows, pe.name)
		refund_row = self.row_for(rows, refund.name)

		self.assertEqual(advance_row["status"], "Open")
		self.assertEqual(advance_row["outstanding"], 1000)

		self.assertEqual(refund_row["direction"], "Received")
		self.assertEqual(refund_row["status"], UNMATCHED_LABEL)
		self.assertEqual(refund_row["outstanding"], -1000)

		# a default "Not Fully Used" filter must still surface the unmatched refund
		open_rows = self.run_report(party_type="Supplier", party=self.supplier, status="Open")
		self.assertIn(refund.name, [row["voucher_no"] for row in open_rows])

	def test_supplier_partial_refund_unreconciled_does_not_touch_the_advance(self):
		pe = self.make_pe("Pay", "Supplier", self.supplier, 1000, self.cash, self.creditors)
		refund = self.make_pe("Receive", "Supplier", self.supplier, 400, self.creditors, self.cash)

		rows = self.run_report(party_type="Supplier", party=self.supplier)
		advance_row = self.row_for(rows, pe.name)
		refund_row = self.row_for(rows, refund.name)

		# unreferenced: the advance's own outstanding is untouched by the refund
		self.assertEqual(advance_row["status"], "Open")
		self.assertEqual(advance_row["outstanding"], 1000)
		self.assertEqual(refund_row["status"], UNMATCHED_LABEL)
		self.assertEqual(refund_row["outstanding"], -400)

	def test_customer_refund_unreconciled_is_its_own_negative_row(self):
		pe = self.make_pe("Receive", "Customer", self.customer, 500, self.cash, self.debtors)
		refund = self.make_pe("Pay", "Customer", self.customer, 500, self.debtors, self.cash)

		rows = self.run_report(party_type="Customer", party=self.customer)
		advance_row = self.row_for(rows, pe.name)
		refund_row = self.row_for(rows, refund.name)

		self.assertEqual(advance_row["status"], "Open")
		self.assertEqual(refund_row["direction"], "Paid")
		self.assertEqual(refund_row["status"], UNMATCHED_LABEL)
		self.assertEqual(refund_row["outstanding"], -500)

	# -- the reconciled case: before and after, mirroring
	#    test_reverse_payment_against_payment_for_supplier exactly --

	def test_supplier_refund_reconciled_against_its_advance_before_and_after(self):
		amount = 4000
		pe = self.make_pe("Pay", "Supplier", self.supplier, amount, self.cash, self.creditors)
		refund = self.make_pe("Receive", "Supplier", self.supplier, amount, self.creditors, self.cash)

		# before reconciling: two independent rows, exactly like the unreconciled cases above
		rows = self.run_report(party_type="Supplier", party=self.supplier)
		self.assertEqual(self.row_for(rows, pe.name)["status"], "Open")
		self.assertEqual(self.row_for(rows, pe.name)["outstanding"], amount)
		self.assertEqual(self.row_for(rows, refund.name)["status"], UNMATCHED_LABEL)
		self.assertEqual(self.row_for(rows, refund.name)["outstanding"], -amount)

		pr = self.make_reconciliation("Supplier", self.supplier, self.creditors)
		self.reconcile(pr)

		pe.reload()
		self.assertEqual(pe.references[0].reference_name, refund.name)

		# after reconciling: fully netted, both sides settled - nothing left open or unmatched
		rows = self.run_report(party_type="Supplier", party=self.supplier)
		self.assertEqual(self.row_for(rows, pe.name)["status"], "Settled")
		self.assertEqual(self.row_for(rows, pe.name)["outstanding"], 0)
		self.assertEqual(self.row_for(rows, refund.name)["status"], "Settled")
		self.assertEqual(self.row_for(rows, refund.name)["outstanding"], 0)

	# -- an advance partly used against a real invoice --

	def test_supplier_advance_partly_allocated_to_an_invoice(self):
		pe = self.make_pe("Pay", "Supplier", self.supplier, 1000, self.cash, self.creditors)
		pi = self.make_pi(400)

		pr = self.make_reconciliation("Supplier", self.supplier, self.creditors)
		self.reconcile(pr)

		pi.reload()
		self.assertEqual(pi.outstanding_amount, 0)

		row = self.row_for(self.run_report(party_type="Supplier", party=self.supplier), pe.name)
		self.assertEqual(row["status"], "Partly")
		self.assertEqual(row["used"], 400)
		self.assertEqual(row["outstanding"], 600)

	# -- a cancelled advance must not appear at all --

	def test_cancelled_payment_entry_is_excluded(self):
		pe = self.make_pe("Pay", "Supplier", self.supplier, 500, self.cash, self.creditors)
		pe.cancel()

		rows = self.run_report(party_type="Supplier", party=self.supplier)
		self.assertNotIn(pe.name, [row["voucher_no"] for row in rows])

	# -- the summary tiles: grouped by the advance's own nature (party_type), never by a row's own
	#    cash direction, and an unmatched refund must not inflate the open-advance counts --

	def test_summary_nets_supplier_refund_into_paid_tile(self):
		"""The bug this fix corrects: a Supplier refund (direction "Received") was landing in
		"Received in Advance, Net" alongside genuine Customer advances, instead of reducing what
		was Paid to that same Supplier. Mirrors the real otoxpert.j.frappe.cloud case: a 51.000
		advance and its unmatched 51.000 refund must net the Paid tile to 0, leave Received
		untouched, and count only the still-open advance (not its refund) as an open advance."""
		pe = self.make_pe("Pay", "Supplier", self.supplier, 51000, self.cash, self.creditors)
		refund = self.make_pe("Receive", "Supplier", self.supplier, 51000, self.creditors, self.cash)

		summary = self.run_summary(party_type="Supplier", party=self.supplier)
		self.assertEqual(summary["Paid in Advance, Net"], 0)
		self.assertEqual(summary["Received in Advance, Net"], 0)
		self.assertEqual(summary["Open Advances"], 1)
		self.assertEqual(summary["Open Over 30 Days"], 0)

	def test_summary_nets_customer_refund_into_received_tile(self):
		pe = self.make_pe("Receive", "Customer", self.customer, 500, self.cash, self.debtors)
		refund = self.make_pe("Pay", "Customer", self.customer, 500, self.debtors, self.cash)

		summary = self.run_summary(party_type="Customer", party=self.customer)
		self.assertEqual(summary["Paid in Advance, Net"], 0)
		self.assertEqual(summary["Received in Advance, Net"], 0)
		self.assertEqual(summary["Open Advances"], 1)
		self.assertEqual(summary["Open Over 30 Days"], 0)
