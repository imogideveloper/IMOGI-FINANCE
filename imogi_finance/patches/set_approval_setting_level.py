"""Approval Setting's Level (National / Branch / Cost Center) for the settings made before it: by their cost
center (the company's root, a group, or not a group); their scope again (its labels changed)."""

import frappe


def execute():
	frappe.reload_doc("imogi_finance", "doctype", "approval_setting")
	for name, cost_center in frappe.get_all("Approval Setting", fields=["name", "cost_center"], as_list=True):
		center = frappe.db.get_value("Cost Center", cost_center, ["is_group", "parent_cost_center"], as_dict=True)
		if not center:
			continue
		level = "Cost Center" if not center.is_group else "Branch" if center.parent_cost_center else "National"
		from imogi_finance.imogi_finance.doctype.approval_setting.approval_setting import scope_of

		frappe.db.set_value("Approval Setting", name, {"level": level, "scope": scope_of(cost_center)}, update_modified=False)
