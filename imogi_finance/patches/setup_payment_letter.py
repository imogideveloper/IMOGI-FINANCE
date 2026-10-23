import frappe

from imogi_finance.jinja import PLAIN_LETTER


def execute():
	"""A first Letter Template (for every branch, the default) with the plain payment letter's wording, and the receipt
	settings' new values where still empty (the users' to change)."""
	frappe.reload_doc("imogi_finance", "doctype", "letter_template")
	frappe.reload_doc("imogi_finance", "doctype", "customer_receipt_settings")
	name = "Permintaan Pembayaran via Transfer"
	if not frappe.db.exists("Letter Template", name):
		frappe.get_doc({
			"doctype": "Letter Template", "template_name": name, "is_default": 1,
			"subject": "Permintaan Pembayaran melalui Transfer", "body": PLAIN_LETTER,
		}).insert(ignore_permissions=True)
	conf = frappe.get_single("Customer Receipt Settings")
	conf.default_letter_template = conf.default_letter_template or name
	conf.receipt_title = conf.receipt_title or "KUITANSI TAGIHAN"
	conf.receipt_note = conf.receipt_note or (
		"Kuitansi ini sah sebagai tanda terima setelah pembayaran diterima efektif di rekening perusahaan. "
		"Pembayaran dengan cek / bilyet giro / transfer dianggap sah setelah dana diterima."
	)
	conf.default_branch = conf.default_branch or ("HO" if frappe.db.exists("Branch", "HO") else None)
	conf.save(ignore_permissions=True)
