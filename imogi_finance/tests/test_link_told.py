"""A Link field's list told (link_told.py): Frappe's own search and rules, with each document's date, amount and whose it is. Reads and
rolled back documents only: run with nothing committed."""

from unittest.mock import patch

import frappe
from frappe.desk import search
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt, formatdate

from imogi_finance import link_told


class TestLinkTold(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def one(self, doctype, name, **filters):
		return next(row for row in link_told.search_link(doctype, name, filters=filters or None) if row["value"] == name)

	def test_frappes_own_list_unchanged(self):
		for doctype in ("Sales Invoice", "Journal Entry", "Employee", "Item", "Cost Center"):
			own, told = search.search_link(doctype, ""), link_told.search_link(doctype, "")
			self.assertEqual(own, [{key: value for key, value in row.items() if key != "told"} for row in told], doctype)
		self.assertFalse(any("told" in row for row in link_told.search_link("Cost Center", "")))

	def test_an_invoice(self):
		inv = frappe.get_last_doc("Sales Invoice", {"docstatus": 1, "is_return": 0, "grand_total": [">", 10]})
		total = flt(inv.rounded_total or inv.grand_total)
		inv.db_set("outstanding_amount", total - 7)
		day, amount, more = self.one("Sales Invoice", inv.name)["told"]
		self.assertEqual((day, amount), (formatdate(inv.posting_date), link_told.money(total - 7)))
		self.assertIn(inv.customer_name, more)
		self.assertIn(link_told.money(total), more)
		inv.db_set("outstanding_amount", 0)
		self.assertEqual(self.one("Sales Invoice", inv.name)["told"][1], link_told.money(total))

	def test_found_by_amount_within_the_same_rules(self):
		inv = frappe.get_last_doc("Sales Invoice", {"docstatus": 1, "is_return": 0})
		inv.db_set("grand_total", 7654321)
		names = lambda txt, **filters: [row["value"] for row in link_told.search_link("Sales Invoice", txt, filters=filters or None)]
		for txt in ("7.654.321", "Rp 7654321", "7.654.321,00"):
			self.assertEqual(names(txt, docstatus=1), [inv.name], txt)
		self.assertEqual(names("7.654.321", docstatus=0), [])
		self.assertEqual(names("7.654.321", customer="nobody at all"), [])

	def test_no_salary(self):
		for doctype in ("Salary Slip", "Salary Structure Assignment", "Payroll Entry"):
			self.assertNotIn("amount", link_told.DOCUMENTS[doctype])
			for row in link_told.search_link(doctype, ""):
				self.assertNotIn("Rp", " ".join(row["told"]))

	def test_not_told_without_the_right_to_read(self):
		names = frappe.get_all("Sales Invoice", limit=2, pluck="name")
		self.assertTrue(link_told.told("Sales Invoice", names))
		frappe.set_user("Guest")
		self.assertEqual(link_told.told("Sales Invoice", names), {})
		self.assertEqual(link_told.owed("Sales Invoice", "customer", ["x"]), {})

	def test_a_whole_list_is_left_alone(self):
		self.assertEqual(link_told.told("Journal Entry", ["x"] * (link_told.MOST + 1)), {})

	def test_gone_wrong_the_list_stays(self):
		with patch.object(link_told, "documents", side_effect=ValueError), patch.object(frappe, "log_error") as logged:
			self.assertEqual(link_told.search_link("Sales Invoice", ""), search.search_link("Sales Invoice", ""))
		self.assertTrue(logged.called)

	def test_customer_and_item(self):
		owing = frappe.get_all("Sales Invoice", {"docstatus": 1, "is_return": 0, "outstanding_amount": [">", 0]}, ["customer", "outstanding_amount"])
		customer = owing[0].customer
		mine = [flt(row.outstanding_amount) for row in owing if row.customer == customer]
		first, second, _more = link_told.told("Customer", [customer])[customer]
		self.assertEqual((first, second), (f"{len(mine)} belum lunas", link_told.money(sum(mine))))
		price = frappe.get_last_doc("Item Price", {"price_list": frappe.db.get_single_value("Selling Settings", "selling_price_list")})
		self.assertEqual(link_told.told("Item", [price.item_code])[price.item_code][1], link_told.money(price.price_list_rate))

	def test_advanced_search(self):
		inv = frappe.get_last_doc("Sales Invoice", {"docstatus": 1})
		inv.db_set("customer_name", "<b>Uji</b>")
		rows = dict(link_told.search_widget("Sales Invoice", inv.name))
		self.assertIn("&lt;b&gt;Uji", rows[inv.name])
		self.assertEqual(link_told.search_widget("Sales Invoice", inv.name, as_dict=True), search.search_widget("Sales Invoice", inv.name, as_dict=True))

	def test_the_guarantees_own(self):
		with patch.object(search, "search_link", return_value=[{"value": "CG-1", "label": "CG-1", "description": "31-12-2026 · Rp 5 · Budi · TRF"}, {"value": "A", "label": "A", "description": ""}]):
			rows = link_told.search_link("CG Register", "", query="imogi_finance.cg_clearing.register_query")
		self.assertEqual([row["told"] for row in rows], [["31-12-2026", "Rp 5", "Budi · TRF"], ["", "", ""]])

	def test_every_doctype_told(self):
		for doctype, about in link_told.DOCUMENTS.items():
			if not frappe.db.exists("DocType", doctype):
				continue
			meta = frappe.get_meta(doctype)
			self.assertTrue(meta.has_field(about["date"]), doctype)
			self.assertTrue(not about.get("amount") or any(meta.has_field(field) for field in about["amount"]), doctype)
			names = frappe.get_all(doctype, limit=5, pluck="name")
			if names:
				self.assertEqual(set(link_told.documents(doctype, names)), set(names), doctype)
