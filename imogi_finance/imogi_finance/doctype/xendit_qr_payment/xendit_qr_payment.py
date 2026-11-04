# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class XenditQRPayment(Document):
	"""One dynamic QRIS code requested from Xendit for a POS checkout - tracks its status
	from creation through the webhook (or polled check_status) that confirms payment.
	See imogi_finance.xendit_qris.
	"""
