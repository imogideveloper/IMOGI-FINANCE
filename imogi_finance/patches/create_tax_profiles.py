import frappe


def execute():
	"""A Tax Profile for each company without one, with the tax accounts its chart has (PPN Masukan, PPN
	Keluaran, Hutang Pajak) when all three are found: once (a profile set by hand is kept)."""
	frappe.reload_doc("imogi_finance", "doctype", "tax_profile")
	from imogi_finance.imogi_finance.doctype.tax_profile.tax_profile import PPN_ACCOUNTS

	for company in frappe.get_all("Company", pluck="name"):
		if frappe.db.exists("Tax Profile", company):
			continue
		accounts = {}
		for fieldname, root_type, name in PPN_ACCOUNTS:
			account = frappe.db.get_value(
				"Account",
				{"company": company, "is_group": 0, "disabled": 0, "root_type": root_type, "account_name": ["like", f"%{name}%"]},
				"name",
				order_by="account_number desc",
			)
			if account:
				accounts[fieldname] = account
		if len(accounts) == len(PPN_ACCOUNTS):
			frappe.get_doc({"doctype": "Tax Profile", "company": company, **accounts}).insert(ignore_permissions=True)
