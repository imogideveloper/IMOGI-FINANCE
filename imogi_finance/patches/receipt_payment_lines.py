"""A receipt's payments by their lines (Payment Entry Reference.customer_receipt): the lines of the payments made
through a receipt before (its header's) set to it where the receipt bills what they pay, and every issued receipt's
paid / outstanding amounts and status again from them."""

import frappe


def execute():
	if not frappe.db.has_column("Payment Entry Reference", "customer_receipt"):
		from imogi_finance.setup import CUSTOM_FIELDS
		from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

		create_custom_fields({"Payment Entry Reference": CUSTOM_FIELDS["Payment Entry Reference"]}, update=True)
	frappe.db.sql(
		"""update `tabPayment Entry Reference` ref
		join `tabPayment Entry` pe on pe.name = ref.parent
		join `tabCustomer Receipt Item` item on item.parent = pe.customer_receipt and item.parenttype = 'Customer Receipt'
			and item.reference_doctype = ref.reference_doctype and item.reference_name = ref.reference_name
		set ref.customer_receipt = pe.customer_receipt
		where ifnull(pe.customer_receipt, '') != '' and ifnull(ref.customer_receipt, '') = ''"""
	)
	from imogi_finance.customer_receipt import update_receipt

	for name in frappe.get_all("Customer Receipt", {"docstatus": 1}, pluck="name"):
		update_receipt(name)
