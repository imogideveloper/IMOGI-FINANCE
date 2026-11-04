# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class XenditSettings(Document):
	"""Xendit API credentials for dynamic QRIS payments in the POS (see imogi_finance.xendit_qris)."""
