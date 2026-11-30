import frappe

# each branch's cost center group ("CODE - Name", the Branch master's name)
BRANCHES = [
	("001 - Bintaro", "Bintaro"),
	("002 - Kalimalang", "Kalimalang"),
	("003 - Cibinong", "Cibinong"),
	("004 - Bandung Cibiru", "Bandung Cibiru"),
	("005 - Karawang", "Karawang"),
	("006 - Surabaya", "Surabaya"),
	("007 - Medan", "Medan"),
	("008 - Bumi Serpong Damai", "Bumi Serpong Damai"),
	("009 - Balikpapan MT Haryono", "Balikpapan MT Haryono"),
	("000 - Head Office", "Head Office"),
]


def execute():
	"""Customer Receipt Settings' first values, set only where still empty (the users' to change): the branches by
	their cost center group (those of each company that exist), the e-materai expense (Biaya Stamp Duty & Pos), and
	the payment letter's account (the default company bank account)."""
	frappe.reload_doc("imogi_finance", "doctype", "customer_receipt_branch")
	frappe.reload_doc("imogi_finance", "doctype", "customer_receipt_settings")
	conf = frappe.get_single("Customer Receipt Settings")
	if not conf.branches:
		for company, abbr in frappe.get_all("Company", ["name", "abbr"], as_list=True):
			for group, branch in BRANCHES:
				cost_center = f"{group} - {abbr}"
				if frappe.db.exists("Cost Center", cost_center) and frappe.db.exists("Branch", branch):
					conf.append("branches", {"cost_center": cost_center, "branch": branch})
	if not conf.stamp_expense_account:
		conf.stamp_expense_account = frappe.db.get_value("Account", {"account_name": "Biaya Stamp Duty & Pos", "is_group": 0, "root_type": "Expense"}, "name", order_by="name desc")
	if not conf.letter_bank_account:
		conf.letter_bank_account = frappe.db.get_value("Bank Account", {"is_company_account": 1, "is_default": 1}, "name") or frappe.db.get_value("Bank Account", {"is_company_account": 1}, "name")
	conf.save(ignore_permissions=True)
