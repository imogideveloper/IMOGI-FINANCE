"""Expense Approval Setting (its Expense Approval Lines) and RFQ PO Approval Setting merged into Approval Setting:
one per cost center, its lines each for Expense Requests (by expense account) or purchases (RFQ/PO). The old
settings' data moved over (same names: the cost center), then their doctypes and tables dropped."""

import frappe

OLD = ("Expense Approval Setting", "RFQ PO Approval Setting", "Expense Approval Line")
LEVEL_FIELDS = [f"level_{level}_{field}" for level in (1, 2, 3) for field in ("user", "min_amount", "max_amount")]


def execute():
	frappe.reload_doc("imogi_finance", "doctype", "approval_line")
	frappe.reload_doc("imogi_finance", "doctype", "approval_setting")

	if frappe.db.table_exists("Expense Approval Setting"):
		for old in frappe.db.sql("select * from `tabExpense Approval Setting`", as_dict=True):
			lines = frappe.db.sql(
				"select * from `tabExpense Approval Line` where parent=%s and parenttype='Expense Approval Setting' order by idx",
				old.name,
				as_dict=True,
			)
			doc = setting(old)
			for line in lines:
				doc.append(
					"approval_lines",
					{"applies_to": "Expense Request", "expense_account": line.expense_account, "all_accounts": line.all_accounts,
						**{field: line.get(field) for field in LEVEL_FIELDS}},
				)
			save(doc)

	if frappe.db.table_exists("RFQ PO Approval Setting"):
		for old in frappe.db.sql("select * from `tabRFQ PO Approval Setting`", as_dict=True):
			doc = setting(old)
			if not any(row.applies_to == "Purchase (RFQ/PO)" for row in doc.approval_lines):
				doc.append("approval_lines", {"applies_to": "Purchase (RFQ/PO)", **{field: old.get(field) for field in LEVEL_FIELDS}})
			save(doc)

	for doctype in OLD:
		if frappe.db.exists("DocType", doctype):
			frappe.delete_doc("DocType", doctype, force=True, ignore_missing=True, ignore_on_trash=True)
		frappe.db.sql_ddl(f"drop table if exists `tab{doctype}`")
	frappe.db.delete("Workspace Sidebar Item", {"link_to": ["in", OLD[:2]]})


def setting(old):
	if frappe.db.exists("Approval Setting", old.cost_center):
		return frappe.get_doc("Approval Setting", old.cost_center)
	return frappe.get_doc({"doctype": "Approval Setting", "cost_center": old.cost_center, "is_active": old.is_active})


def save(doc):
	doc.flags.ignore_permissions = True
	doc.flags.ignore_links = True
	doc.save() if not doc.is_new() else doc.insert()
