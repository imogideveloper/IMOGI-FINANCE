import frappe


def execute():
	"""A sales tax template for a used motor vehicle's PPN (besaran tertentu, PMK 65/2022: 10% of the PPN rate of
	the selling price, 1.1%), its Faktur Pajak's Kode Transaksi 05: for each company with a Tax Profile, once
	(insert-only: one changed by hand is kept). Not the default: chosen on the invoice (or its order). No "%" in
	its name: Frappe cannot open a document whose name has one."""
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	from imogi_finance.setup import CUSTOM_FIELDS

	# (its field first: patches run before after_migrate makes it)
	create_custom_fields({"Sales Taxes and Charges Template": CUSTOM_FIELDS["Sales Taxes and Charges Template"]}, update=True)
	for profile in frappe.get_all("Tax Profile", ["company", "ppn_output_account"]):
		abbr = frappe.get_cached_value("Company", profile.company, "abbr")
		if frappe.db.exists("Sales Taxes and Charges Template", f"PPN Mobil Bekas - {abbr}"):
			continue
		frappe.get_doc(
			{
				"doctype": "Sales Taxes and Charges Template",
				"title": "PPN Mobil Bekas",
				"company": profile.company,
				"coretax_trx_code": "05 - Besaran tertentu",
				"taxes": [
					{
						"charge_type": "On Net Total",
						"account_head": profile.ppn_output_account,
						"rate": 1.1,
						"description": "PPN Besaran Tertentu 1,1% (Kendaraan Bermotor Bekas)",
					}
				],
			}
		).insert(ignore_permissions=True)
