# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

# the transaction code (first two digits of a tax invoice number) -> PPN type
PPN_TYPE_BY_CODE = {
	"01": "Standard",
	"02": "To Bendahara / Pemungut",
	"03": "To Bendahara / Pemungut",
	"04": "DPP Nilai Lain",
	"05": "Besaran Tertentu",
	"07": "Tidak Dipungut",
	"08": "Dibebaskan",
}


class TaxInvoiceOCRUpload(Document):
	"""A tax invoice (Faktur Pajak), input (a supplier's) or output (ours): its PDF, the figures read from it
	(imogi_finance.tax_invoice_ocr) or typed, and the document it is used in. Named after its number (renamed
	when the number is known: read, or typed and saved)."""

	def autoname(self):
		self.fp_no = normalize_fp_no(self.fp_no)
		if self.fp_no:
			self.name = self.fp_no
		else:
			self.name = "UPLOAD-" + frappe.generate_hash(length=8).upper()
		self.upload_ref = self.name

	def validate(self):
		self.fp_no = normalize_fp_no(self.fp_no)
		self.seller_npwp = format_npwp(self.seller_npwp)
		self.buyer_npwp = format_npwp(self.buyer_npwp)
		# the other party's NPWP: what the document's supplier / customer is checked against
		self.npwp = self.seller_npwp if self.direction == "Input" else self.buyer_npwp
		self.party_name = self.seller_name if self.direction == "Input" else self.buyer_name
		self.transaction_code = digits(self.fp_no)[:2] or None
		if not self.ppn_type and self.transaction_code:
			self.ppn_type = PPN_TYPE_BY_CODE.get(self.transaction_code, "Other")
		if not flt(self.tax_rate) and flt(self.dpp):
			self.tax_rate = round(flt(self.ppn) / flt(self.dpp) * 100, 2)
		if self.fp_no and (other := self.duplicate()):
			message = _("Tax Invoice No {0} is uploaded already ({1}).").format(frappe.bold(self.fp_no), frappe.bold(other))
			if frappe.get_cached_doc("Tax Invoice OCR Settings").block_duplicate:
				frappe.throw(message, title=_("Duplicate Tax Invoice"))
			frappe.msgprint(message, indicator="orange", alert=True)
		self.set_used_in()

	def on_update(self):
		"""A new or changed PDF is read at once (in the background), when OCR is on; not while the reading
		itself saves the result."""
		if self.flags.from_ocr or not self.tax_invoice_file or self.ocr_status in ("Queued", "Processing"):
			return
		before = self.get_doc_before_save()
		if before and before.tax_invoice_file == self.tax_invoice_file:
			return
		if frappe.get_cached_doc("Tax Invoice OCR Settings").enable_ocr:
			from imogi_finance.tax_invoice_ocr import read_tax_invoice

			read_tax_invoice(self.name)
			self.ocr_status = "Queued"

	def duplicate(self):
		return frappe.db.get_value(
			"Tax Invoice OCR Upload",
			{"fp_no": self.fp_no, "name": ["!=", self.name], "verification_status": ["!=", "Rejected"]},
			"name",
		)

	def set_used_in(self):
		"""FP Status: Used when a document (Expense Request, Purchase / Sales Invoice, purchase request, not cancelled) has this tax
		invoice (its Tax Invoice No); Used In is that document."""
		from imogi_finance.tax_invoice_check import DOCUMENTS

		found = None
		for doctype in DOCUMENTS:
			filters = {"docstatus": ["<", 2]}
			name = frappe.db.get_value(doctype, {**filters, "tax_invoice": self.name}, "name") or (
				self.fp_no and frappe.db.get_value(doctype, {**filters, "tax_invoice_no": self.fp_no}, "name")
			)
			if name:
				found = (doctype, name)
				break
		self.reference_doctype, self.reference_name = found or (None, None)
		self.fp_status = "Used" if found else "Available"


def digits(value):
	return re.sub(r"\D", "", value or "")


def normalize_fp_no(value):
	"""A tax invoice number as written on it, without spaces (010.001-26.00000003; Coretax: 17 digits)."""
	return re.sub(r"\s+", "", value or "") or None


def format_npwp(value):
	"""An NPWP as it is written: the 15-digit one dotted (02.798.323.8-014.000), the 16-digit (NIK based) one as
	it is."""
	number = digits(value)
	if len(number) == 15:
		return f"{number[:2]}.{number[2:5]}.{number[5:8]}.{number[8]}-{number[9:12]}.{number[12:]}"
	return number or (value or "").strip() or None


def rename_to_number(name):
	"""The upload named after its tax invoice number, once known (links to it follow)."""
	fp_no = frappe.db.get_value("Tax Invoice OCR Upload", name, "fp_no")
	if fp_no and fp_no != name and not frappe.db.exists("Tax Invoice OCR Upload", fp_no):
		frappe.rename_doc("Tax Invoice OCR Upload", name, fp_no, force=True, show_alert=False)
		return fp_no
	return name


@frappe.whitelist()
def rename_after_save(name: str):
	"""The form, after saving a typed number: named after it."""
	frappe.get_doc("Tax Invoice OCR Upload", name).check_permission("write")
	return rename_to_number(name)


def refresh_used_in(fp_no=None, name=None):
	"""A document took or left a tax invoice: its upload's FP Status / Used In follow."""
	name = name or (frappe.db.get_value("Tax Invoice OCR Upload", {"fp_no": fp_no}, "name") if fp_no else None)
	if not name or not frappe.db.exists("Tax Invoice OCR Upload", name):
		return
	doc = frappe.get_doc("Tax Invoice OCR Upload", name)
	before = (doc.fp_status, doc.reference_doctype, doc.reference_name)
	doc.set_used_in()
	if (doc.fp_status, doc.reference_doctype, doc.reference_name) != before:
		doc.db_set({"fp_status": doc.fp_status, "reference_doctype": doc.reference_doctype, "reference_name": doc.reference_name})
