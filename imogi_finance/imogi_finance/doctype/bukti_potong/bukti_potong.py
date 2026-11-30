# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class BuktiPotong(Document):
	"""One income tax withholding and its Bukti Potong (imogi_finance/bukti_potong.py makes them from the payments and
	invoices): its status follows its Bukti Potong's number (Pending: none yet; Complete) unless its source is
	cancelled."""

	def validate(self):
		if self.status != "Cancelled":
			self.status = "Complete" if (self.bupot_no or "").strip() else "Pending"
