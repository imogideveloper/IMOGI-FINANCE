import frappe


def execute():
	"""Tax Payment Batch's status (Draft / Paid / Cancelled, for its list), for the ones made before it."""
	frappe.reload_doc("imogi_finance", "doctype", "tax_payment_batch")
	for docstatus, status in ((0, "Draft"), (1, "Paid"), (2, "Cancelled")):
		frappe.db.sql("update `tabTax Payment Batch` set status = %s where docstatus = %s", (status, docstatus))
