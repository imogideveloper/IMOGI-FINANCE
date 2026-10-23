import frappe

# the prepaid accounts, one per kind (1151.000 Biaya di Bayar di Muka), and the expense accounts each takes:
# (number, name, [expense account numbers])
PREPAID = [
	("1151.002", "Sewa Dibayar di Muka", ["5110.015", "5110.016", "5130.013", "5230.004"]),
	("1151.003", "Asuransi Dibayar di Muka", ["5110.009", "5120.004", "5130.014", "5220.006", "5230.005"]),
	("1151.004", "Perizinan Dibayar di Muka", ["5130.016", "5130.017", "5230.014", "5230.015"]),
	("1151.005", "PBB Dibayar di Muka", ["5510.006"]),
	("1151.006", "Langganan Dibayar di Muka", ["5130.011", "5230.012"]),
]
OTHER = ("1151.00111", "Biaya Dibayar di Muka Lainnya")


def execute():
	"""Deferred Expense: its prepaid accounts (made once: one renamed or removed by hand stays so), the
	catch-all prepaid account's name corrected, Deferred Expense Settings filled when empty, and ERPNext's
	deferred booking by whole months (equal each month, as Indonesian books do)."""
	frappe.reload_doc("imogi_finance", "doctype", "deferred_expense_account")
	frappe.reload_doc("imogi_finance", "doctype", "deferred_expense_settings")
	settings = frappe.get_single("Deferred Expense Settings")
	fill = not settings.accounts
	for company in frappe.get_all("Company", pluck="name"):
		parent = frappe.db.get_value("Account", {"company": company, "account_number": "1151.000", "is_group": 1}, "name")
		if not parent:
			continue
		for number, name, expenses in PREPAID:
			account = frappe.db.get_value("Account", {"company": company, "account_number": number}, "name")
			if not account:
				account = frappe.get_doc(
					{"doctype": "Account", "company": company, "parent_account": parent, "account_number": number,
						"account_name": name, "root_type": "Asset", "report_type": "Balance Sheet", "is_group": 0}
				).insert(ignore_permissions=True).name
			if fill:
				for expense_number in expenses:
					expense = frappe.db.get_value("Account", {"company": company, "account_number": expense_number, "is_group": 0}, "name")
					if expense:
						settings.append("accounts", {"expense_account": expense, "prepaid_account": account, "default_periods": 12})
		other = frappe.db.get_value("Account", {"company": company, "account_number": OTHER[0]}, ["name", "account_name"], as_dict=True)
		if other and other.account_name != OTHER[1] and "d Bayar" in other.account_name:
			from erpnext.accounts.doctype.account.account import update_account_number

			update_account_number(other.name, OTHER[1], OTHER[0])
	if fill and settings.accounts:
		settings.enable_deferred_expense = 1
		settings.save(ignore_permissions=True)
	frappe.db.set_single_value("Accounts Settings", "book_deferred_entries_based_on", "Months")
