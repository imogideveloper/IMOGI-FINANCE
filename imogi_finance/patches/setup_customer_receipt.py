import frappe

# each branch's cost center group (the Branch master's names: Toyota Trust <city>, HO)
BRANCHES = [
	("AAT-001 Bintaro", "Toyota Trust Bintaro"),
	("AAT-002 Kalimalang", "Toyota Trust Kalimalang"),
	("AAT-003 Cibinong", "Toyota Trust Cibinong"),
	("AAT-004 Bandung Cibiru", "Toyota Trust Bandung Cibiru"),
	("AAT-005 Karawang", "Toyota Trust Karawang"),
	("AAT-006 Surabaya", "Toyota Trust Surabaya"),
	("AAT-007 Medan", "Toyota Trust Medan"),
	("AAT-008 BSD", "Toyota Trust Bumi Serpong Damai"),
	("AAT-009 Balikpapan", "Toyota Trust Balikpapan MT Haryono"),
	("Head Office", "HO"),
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
