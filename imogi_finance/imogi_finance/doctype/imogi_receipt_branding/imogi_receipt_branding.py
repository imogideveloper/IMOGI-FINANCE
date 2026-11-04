# Copyright (c) 2026, Imogi and contributors

from frappe.model.document import Document


class IMOGIReceiptBranding(Document):
	def validate(self):
		self.prefix = (self.prefix or "").strip().upper()
