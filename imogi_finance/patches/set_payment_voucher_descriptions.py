import frappe


def execute():
	"""Expense Description for the Payment Voucher's lines too (applies_to): the ones before it the Expense
	Request's; the voucher lines written before it each their nearest one (the demo vouchers')."""
	from imogi_finance.setup import ensure_expense_descriptions

	frappe.reload_doc("imogi_finance", "doctype", "expense_description")
	frappe.db.sql("update `tabExpense Description` set applies_to = 'Expense Request' where ifnull(applies_to, '') = ''")
	ensure_expense_descriptions()
	nearest = {
		"Admin bulanan rekening BCA September": "Admin bulanan bank",
		"Jasa giro BCA September": "Bunga jasa giro",
		"Setor PPh 23 masa September": "Setoran PPh 23",
		"Setor PPh 4(2) sewa masa September": "Setoran PPh 4(2)",
		"PPN kurang bayar masa September": "Setoran PPN",
		"Top up kas kecil Bintaro": "Pengisian kas kecil",
		"Sumbangan acara warga": "Sumbangan & donasi",
	}
	for old, new in nearest.items():
		if frappe.db.exists("Expense Description", new):
			frappe.db.sql("update `tabAdministrative Payment Voucher Item` set description = %s where description = %s", (new, old))
