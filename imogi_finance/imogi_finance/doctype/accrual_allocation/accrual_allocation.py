# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class AccrualAllocation(Document):
	"""A part of an accrual settled (or reserved) by a document: written by accrual.py only, never by hand."""
