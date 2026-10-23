import frappe


def execute():
	"""Transfer Application Settings' first values, where still empty (the users' to change): paid from the default
	company bank account; lines paying Purchase Invoices and Expense Requests (by their invoice)."""
	frappe.reload_doc("imogi_finance", "doctype", "transfer_application_settings")
	conf = frappe.get_single("Transfer Application Settings")
	if conf.get("__setup_done"):
		return
	if not conf.default_bank_account:
		conf.default_bank_account = frappe.db.get_value("Bank Account", {"is_company_account": 1, "is_default": 1}, "name")
	conf.prepared_title = conf.prepared_title or "Finance Staff"
	if not conf.mode_of_payment and frappe.db.exists("Mode of Payment", "Wire Transfer"):
		conf.mode_of_payment = "Wire Transfer"
	if not any(conf.get(field) for field in ("allow_purchase_invoice", "allow_expense_request", "allow_purchase_order", "allow_expense_claim", "allow_no_reference")):
		conf.allow_purchase_invoice = 1
		conf.allow_expense_request = 1
	conf.save(ignore_permissions=True)
