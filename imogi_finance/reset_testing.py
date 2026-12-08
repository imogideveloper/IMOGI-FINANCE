"""Reset Data Testing.

Wipe every company's transaction data (documents *and* their ledger results: GL Entry, Stock Ledger
Entry, Payment Ledger Entry, etc.) while keeping all master / setup data, by driving ERPNext's own
Transaction Deletion Record. For Administrator only; meant to clear trial transactions during UAT.

Masters kept = ERPNext's get_doctypes_to_be_ignored() (Account, Cost Center, Warehouse, Employee,
Customer, Supplier, BOM, ...) plus whatever imogi apps list under the `company_data_to_be_ignored`
hook (Approval Setting, Tax Profile, Budget Plan).
"""

import frappe
from frappe import _


@frappe.whitelist()
def reset_transactions():
	if frappe.session.user != "Administrator":
		frappe.throw(_("Only the Administrator can reset testing data."), frappe.PermissionError)

	from erpnext.setup.doctype.transaction_deletion_record.transaction_deletion_record import (
		get_doctypes_to_be_ignored,
	)

	ignored = get_doctypes_to_be_ignored()
	companies = frappe.get_all("Company", pluck="name")
	if not companies:
		frappe.throw(_("No Company found."))

	records = []
	for company in companies:
		running = frappe.db.exists(
			"Transaction Deletion Record",
			{"company": company, "status": ["in", ["Running", "Queued"]], "docstatus": 1},
		)
		if running:
			frappe.throw(
				_("A reset is already running for {0} ({1}). Please wait for it to finish.").format(company, running)
			)

		doc = frappe.new_doc("Transaction Deletion Record")
		doc.company = company
		# populate the masters-to-ignore BEFORE generating the delete list, so generate_to_delete_list
		# excludes them (this mirrors exactly what the Transaction Deletion Record form does on load).
		for dt in ignored:
			doc.append("doctypes_to_be_ignored", {"doctype_name": dt})
		doc.insert(ignore_permissions=True)
		doc.generate_to_delete_list()
		doc.reload()
		doc.submit()  # deletion runs in the background queue
		records.append(doc.name)

	return {"records": records, "companies": companies}
