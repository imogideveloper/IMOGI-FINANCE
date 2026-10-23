# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class PaymentVoucherReason(Document):
	"""Why money is paid or received without an invoice (Administrative Payment Voucher): bank charges, a tax
	payment, petty cash, a refund ...; some need a supporting document attached."""
