# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class TaxInvoiceOCRSettings(Document):
	"""How tax invoice PDFs are read (see imogi_finance.tax_invoice_ocr)."""

	def validate(self):
		if self.enable_ocr and self.ocr_provider == "Google Vision" and not self.google_vision_service_account_file:
			frappe.throw(_("Attach the Google Cloud service account key (JSON) to use Google Vision."))
		if self.google_vision_service_account_file and not self.google_vision_service_account_file.startswith("/private/"):
			frappe.throw(_("Attach the service account key as a private file: it is a secret."))
