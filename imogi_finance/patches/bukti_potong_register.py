"""The Bukti Potong register filled from what was there before it: Out, every submitted Purchase Invoice's withholdings
(its Tax Withholding Entries). In comes from the payments as they are submitted (auto_trust)."""

import frappe


def execute():
	frappe.reload_doc("imogi_finance", "doctype", "bukti_potong")
	from imogi_finance.bukti_potong import purchase_invoice_changed

	names = frappe.db.sql(
		"""select distinct parent from `tabTax Withholding Entry`
		where parenttype = 'Purchase Invoice' and docstatus = 1 and withholding_amount != 0""",
		pluck=True,
	)
	for name in names:
		purchase_invoice_changed(frappe.get_doc("Purchase Invoice", name), "on_submit")
