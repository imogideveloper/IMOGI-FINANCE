import frappe


def execute():
	"""The budget requests waiting for approval when the reason became a list (Budget Request Reason): theirs
	picked from it (their words stay as their Details)."""
	from imogi_finance.setup import ensure_budget_request_reasons

	frappe.reload_doc("imogi_finance", "doctype", "budget_request_reason")
	ensure_budget_request_reasons()
	for doctype, name, reason in (
		("Additional Budget Request", "ABR-2026-00002", "Promosi & pameran"),
		("Budget Reclass Request", "BRR-2026-00001", "Sisa budget dipindah"),
	):
		if frappe.db.exists(doctype, name) and not frappe.db.get_value(doctype, name, "budget_reason"):
			frappe.db.set_value(doctype, name, "budget_reason", reason, update_modified=False)
