# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class PaymentVoucherSettings(Document):
	pass


def posting_roles():
	"""Who posts an approved Payment Voucher (its settings): the accounts team, or Accounts Managers only."""
	if frappe.db.get_single_value("Payment Voucher Settings", "posting_by") == "Accounts Manager only":
		return ("Accounts Manager", "System Manager")
	return ("Accounts Manager", "Accounts User", "System Manager")
