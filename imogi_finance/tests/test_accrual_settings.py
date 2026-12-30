"""Accrual Settings of a company (accrual.settings): its switches and variance limits. Inside a transaction rolled back: run
with nothing committed."""

import unittest

import frappe

from imogi_finance import accrual
from imogi_finance.tests import test_accrual_release

M = 1000000


class TestAccrualSettings(test_accrual_release.TestAccrualRelease):
	def set(self, **values):
		doc = frappe.get_doc("Accrual Settings", self.company)
		doc.update(values)
		doc.save()

	def as_role(self, *roles):
		kept = frappe.get_roles
		self.addCleanup(setattr, frappe, "get_roles", kept)
		frappe.get_roles = lambda *a: list(roles)
		return kept

	def test_new_ones_start_on_without_limits(self):
		of = accrual.settings(self.company)
		self.assertEqual((of.enabled, of.match_bills, of.allow_release, of.variance_percent, of.variance_amount), (1, 1, 1, 0, 0))
		self.assertFalse(accrual.is_enabled("No Such Company"))
		self.refused(lambda: self.set(variance_percent=-1))

	def test_bills_not_matched(self):
		reg = self.register()
		self.set(match_bills=0)
		doc = self.request(self.line(5 * M))
		self.assertEqual((doc.items[0].is_accrual, self.held(doc)), (0, []))
		self.invoice(doc)
		paid = self.voucher(self.line(M))
		paid.post()
		self.assertEqual((self.left(reg), self.balance(self.expense[0])), (("Open", 5 * M), 11 * M))
		# accruals are still registered and released
		self.releasing(reg, 5 * M)
		self.assertEqual(self.left(self.register(service_reference="PLN-10002")), ("Open", 5 * M))
		self.assertEqual(self.left(reg), ("Released", 0))

	def test_what_was_reserved_is_finished(self):
		for switch in ("match_bills", "enabled"):
			with self.subTest(switch):
				self.set(enabled=1, match_bills=1)
				one = self.register(service_reference=f"{switch}-1")
				two = self.register(service_reference=f"{switch}-2")
				bill = self.request(self.line(5 * M, service_reference=one.service_reference))
				paid = self.voucher(self.line(5 * M, service_reference=two.service_reference))
				self.set(**{switch: 0})
				self.invoice(bill)
				paid.post()
				self.assertEqual((self.left(one), self.left(two)), (("Cleared", 0), ("Cleared", 0)))

	def test_releases_not_allowed(self):
		reg = self.register()
		waiting = self.releasing(reg, M, approve=False)
		done = self.releasing(reg, M)
		self.set(allow_release=0)
		self.refused(lambda: self.releasing(reg, M, submit=False), words="turned off")
		self.refused(waiting.approve, words="turned off")
		waiting.reload()
		waiting.reject("turned off")
		done.reload()
		done.cancel()
		self.assertEqual(accrual.available_of(reg.name), 5 * M)
		# bills are matched as before
		self.assertEqual(self.request(self.line(5 * M)).items[0].accrual_matching, "Matched")

	def test_variance_limits(self):
		cases = [  # percent, amount, type's percent, bill, held
			(10, 0, 0, 5500000, False), (10, 0, 0, 5500001, True), (10, 0, 0, 4400000, True),
			(0, 200000, 0, 5200000, False), (0, 200000, 0, 5200001, True),
			(50, 200000, 0, 5300000, True), (5, 0, 20, 5900000, False), (50, 0, 2, 5200000, True), (0, 0, 0, 9 * M, False),
		]  # fmt: skip
		for n, (percent, amount, own, bill, held) in enumerate(cases):
			with self.subTest(case=n):
				self.set(variance_percent=percent, variance_amount=amount)
				self.kind.reload()
				self.kind.variance_threshold = own
				self.kind.save()
				reg = self.register(service_reference=f"CASE-{n}")
				invoice = self.invoice(None, self.line(bill, service_reference=reg.service_reference), submit=False)
				self.assertEqual(bool(invoice.items[0].accrual_note), held)
				self.assertEqual(invoice.items[0].accrual_matching, "Matched")
				if held:
					kept = self.as_role("Accounts User")
					self.refused(invoice.submit, words="Accounts Manager")
					frappe.get_roles = kept
					invoice.reload()
				else:
					kept = self.as_role("Accounts User")
				invoice.submit()
				frappe.get_roles = kept
				self.assertEqual(self.left(reg), ("Cleared", 0))

	def test_a_voucher_above_its_limit(self):
		self.set(variance_amount=100000)
		reg = self.register()
		doc = self.voucher(self.line(5500000))
		kept = self.as_role("Accounts User")
		self.refused(doc.post, words="Accounts Manager")
		frappe.get_roles = kept
		doc.reload()
		doc.post()
		self.assertEqual(self.left(reg), ("Cleared", 0))


def load_tests(loader, tests, pattern):
	# (the phases have their own files)
	return unittest.TestSuite(TestAccrualSettings(n) for n in vars(TestAccrualSettings) if n.startswith("test_"))
