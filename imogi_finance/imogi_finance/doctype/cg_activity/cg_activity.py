# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class CGActivity(Document):
	"""What happened to a Customer Guarantee, one line an event; written by customer_guarantee.log only, never changed."""
