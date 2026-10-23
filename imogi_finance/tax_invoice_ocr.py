"""Reading a Tax Invoice (Faktur Pajak) PDF into its fields.

The text comes from the PDF itself when it has one (e-Faktur / Coretax PDFs do: free and instant), otherwise
from Google Vision OCR (scans and photos), as Tax Invoice OCR Settings say; tax_invoice_parser turns it into
the number, date, NPWP and amounts. Reading runs in the background (Google Vision can take a while); the
Tax Invoice's status follows it (Queued, Processing, Done, Failed) and the document it belongs to (e.g. an
Expense Request) gets the result.
"""

import base64
import io
import json

import frappe
from frappe import _
from frappe.utils import cint, flt, now_datetime

from imogi_finance.tax_invoice_parser import parse_faktur_pajak_text

SETTINGS = "Tax Invoice OCR Settings"
PROVIDERS = ("PDF Text Only", "Google Vision")
DEFAULT_ENDPOINT = "https://vision.googleapis.com/v1/files:annotate"
# the parser's keys -> Tax Invoice fields
FIELD_MAP = {
	"fp_no": "fp_no",
	"fp_date": "fp_date",
	"npwp": "seller_npwp",
	"harga_jual": "harga_jual",
	"potongan_harga": "potongan_harga",
	"uang_muka": "uang_muka",
	"dpp": "dpp",
	"ppn": "ppn",
	"ppnbm": "ppnbm",
	"tax_rate": "tax_rate",
}
# a text with these is a tax invoice's (enough to parse without OCR)
MARKERS = ("faktur pajak", "dasar pengenaan pajak", "npwp")


def get_settings():
	settings = frappe.get_cached_doc(SETTINGS)
	return settings


# ---- text ---------------------------------------------------------------------------------------------------


def read_pdf(file_url):
	"""The bytes of an attached PDF (refused when not a PDF or above the size limit)."""
	file = frappe.get_doc("File", {"file_url": file_url})
	content = file.get_content()
	if isinstance(content, str):
		content = content.encode()
	if not content or not content.lstrip()[:5].startswith(b"%PDF"):
		frappe.throw(_("The tax invoice file must be a PDF."))
	limit = cint(get_settings().ocr_file_max_mb) or 10
	if len(content) > limit * 1024 * 1024:
		frappe.throw(_("The tax invoice file is above {0} MB.").format(limit))
	return content


def text_layer(content):
	"""The text the PDF carries (e-Faktur / Coretax PDFs), page by page; empty for a scan."""
	from pypdf import PdfReader

	try:
		reader = PdfReader(io.BytesIO(content))
		return "\n\n".join((page.extract_text() or "").strip() for page in reader.pages[:5]).strip()
	except Exception:
		return ""


def looks_like_tax_invoice(text):
	lower = (text or "").lower()
	return sum(marker in lower for marker in MARKERS) >= 2


def google_vision_text(content, settings):
	"""OCR of the PDF by Google Vision (files:annotate, DOCUMENT_TEXT_DETECTION) with the service account of the
	settings: the text of its pages and the confidence (0 to 1)."""
	import requests

	request = {
		"inputConfig": {"mimeType": "application/pdf", "content": base64.b64encode(content).decode()},
		"features": [{"type": "DOCUMENT_TEXT_DETECTION"}],
		"pages": list(range(1, max(cint(settings.ocr_max_pages) or 5, 1) + 1)),
	}
	if settings.ocr_language:
		request["imageContext"] = {"languageHints": [settings.ocr_language]}
	response = requests.post(
		settings.google_vision_endpoint or DEFAULT_ENDPOINT,
		json={"requests": [request]},
		headers={"Authorization": f"Bearer {google_token(settings)}"},
		timeout=60,
	)
	if response.status_code != 200:
		frappe.throw(_("Google Vision answered {0}: {1}").format(response.status_code, response.text[:500]))
	texts, confidences = [], []
	for entry in response.json().get("responses") or []:
		# a PDF's pages come nested, one response each
		for page in entry.get("responses") or [entry]:
			annotation = page.get("fullTextAnnotation") or {}
			text = annotation.get("text") or ((page.get("textAnnotations") or [{}])[0].get("description"))
			if text:
				texts.append(text.strip())
			confidences += [flt(p.get("confidence")) for p in annotation.get("pages") or [] if "confidence" in p]
	return "\n\n".join(texts).strip(), max(confidences) if confidences else 0


def google_token(settings):
	"""An access token of the Google Cloud service account (its JSON key attached to the settings)."""
	if not settings.google_vision_service_account_file:
		frappe.throw(_("Attach the Google Cloud service account key (JSON) in Tax Invoice OCR Settings."))
	try:
		from google.auth.transport.requests import Request
		from google.oauth2 import service_account
	except ImportError:
		frappe.throw(_("The google-auth package is missing on the server."))
	file = frappe.get_doc("File", {"file_url": settings.google_vision_service_account_file})
	try:
		info = json.loads(file.get_content())
	except ValueError:
		frappe.throw(_("The Google Cloud service account key is not valid JSON."))
	credentials = service_account.Credentials.from_service_account_info(
		info, scopes=["https://www.googleapis.com/auth/cloud-platform"]
	)
	credentials.refresh(Request())
	return credentials.token


# ---- reading ------------------------------------------------------------------------------------------------


@frappe.whitelist()
def read_tax_invoice(name: str):
	"""Read a Tax Invoice OCR Upload's PDF: queued for the background worker (Queued -> Processing -> Done / Failed)."""
	doc = frappe.get_doc("Tax Invoice OCR Upload", name)
	doc.check_permission("write")
	settings = get_settings()
	if not settings.enable_ocr:
		frappe.throw(_("Tax Invoice OCR is off. Turn it on in Tax Invoice OCR Settings."))
	if not doc.tax_invoice_file:
		frappe.throw(_("Attach the tax invoice PDF first."))
	doc.db_set({"ocr_status": "Queued", "ocr_error": None})
	frappe.enqueue(
		"imogi_finance.tax_invoice_ocr.process",
		queue="long",
		timeout=600,
		name=name,
		user=frappe.session.user,
		enqueue_after_commit=True,
		job_id=f"tax_invoice_ocr::{name}",
		deduplicate=True,
	)
	doc.notify_update()
	return "Queued"


def process(name, user=None):
	"""The background job: text (the PDF's own, else Google Vision), parsed into the Tax Invoice; the document
	it belongs to is told (realtime) so its form takes the result."""
	previous_name = name
	doc = frappe.get_doc("Tax Invoice OCR Upload", name)
	doc.db_set({"ocr_status": "Processing", "ocr_started_on": now_datetime()})
	doc.notify_update()
	frappe.db.commit()
	frappe.db.savepoint("tax_invoice_ocr")
	try:
		settings = get_settings()
		content = read_pdf(doc.tax_invoice_file)
		text, confidence, source = text_layer(content), 1.0, "PDF Text"
		if not looks_like_tax_invoice(text):
			if settings.ocr_provider != "Google Vision":
				frappe.throw(
					_("The PDF has no readable text (a scan?). Set the OCR provider to Google Vision to read scans.")
				)
			text, confidence = google_vision_text(content, settings)
			source = "Google Vision"
		if not text:
			frappe.throw(_("No text was found in the tax invoice PDF."))
		parsed, parse_confidence = parse_faktur_pajak_text(text)
		doc.reload()
		for key, fieldname in FIELD_MAP.items():
			if parsed.get(key) not in (None, ""):
				doc.set(fieldname, parsed[key])
		# the parties, from the parser's summary (its notes)
		try:
			invoice = json.loads(parsed.get("notes") or "{}").get("faktur_pajak") or {}
		except ValueError:
			invoice = {}
		seller, buyer = invoice.get("pengusaha_kena_pajak") or {}, invoice.get("pembeli") or {}
		doc.seller_name = seller.get("nama") or doc.seller_name
		doc.buyer_name = buyer.get("nama") or doc.buyer_name
		doc.buyer_npwp = buyer.get("npwp") or doc.buyer_npwp
		if doc.tax_rate and doc.tax_rate < 1:
			doc.tax_rate = flt(doc.tax_rate) * 100  # the parser gives a ratio (0.11)
		doc.ocr_text = text
		doc.ocr_source = source
		doc.ocr_confidence = round(min(confidence, parse_confidence or confidence) * 100, 1)
		doc.ocr_status = "Done"
		doc.ocr_error = None
		doc.flags.ignore_permissions = True
		doc.flags.from_ocr = True
		doc.save()
		from imogi_finance.imogi_finance.doctype.tax_invoice_ocr_upload.tax_invoice_ocr_upload import rename_to_number

		name = rename_to_number(doc.name)
		frappe.db.commit()
	except Exception as e:
		frappe.db.rollback(save_point="tax_invoice_ocr")
		message = str(e) if isinstance(e, frappe.ValidationError) else repr(e)
		frappe.db.set_value("Tax Invoice OCR Upload", name, {"ocr_status": "Failed", "ocr_error": message[:1000]})
		frappe.db.commit()
		if not isinstance(e, frappe.ValidationError):
			frappe.log_error(title=f"Tax Invoice OCR {name}")
	doc = frappe.get_doc("Tax Invoice OCR Upload", name)
	doc.notify_update()
	# previous_name: the upload's name before it took its tax invoice number (its open form follows)
	frappe.publish_realtime(
		"imogi_tax_invoice_read", {**result(doc), "previous_name": previous_name}, user=user, after_commit=True
	)


def result(doc):
	"""What the document of a Tax Invoice takes from it."""
	return {
		"tax_invoice": doc.name,
		"reference_doctype": doc.reference_doctype,
		"reference_name": doc.reference_name,
		"ocr_status": doc.ocr_status,
		"ocr_error": doc.ocr_error,
		"fp_no": doc.fp_no,
		"fp_date": doc.fp_date,
		"npwp": doc.npwp,  # formatted by the Tax Invoice
		"dpp": doc.dpp,
		"ppn": doc.ppn,
	}


@frappe.whitelist()
def read_for(doctype: str, name: str, file_url: str, company: str):
	"""Read the tax invoice PDF of a document (its Tax tab): its Tax Invoice made (or updated with the new
	file) and read; the form gets the result by realtime (see result())."""
	frappe.get_doc(doctype, name).check_permission("write")
	existing = frappe.db.get_value("Tax Invoice OCR Upload", {"reference_doctype": doctype, "reference_name": name, "docstatus": 0}, "name")
	from imogi_finance.tax_invoice_check import DOCUMENTS

	doc = frappe.get_doc("Tax Invoice OCR Upload", existing) if existing else frappe.new_doc("Tax Invoice OCR Upload")
	doc.update(
		{
			"direction": DOCUMENTS[doctype]["direction"],
			"company": company,
			"tax_invoice_file": file_url,
			"reference_doctype": doctype,
			"reference_name": name,
		}
	)
	doc.save()  # a new / changed file is read on save; the same one again on request
	if doc.ocr_status not in ("Queued", "Processing"):
		read_tax_invoice(doc.name)
	return doc.name


@frappe.whitelist()
def reading(name: str):
	"""For forms waiting on a reading (realtime may not reach them): the upload's status and result, found also
	by the name it had before taking its tax invoice number."""
	current = name if frappe.db.exists("Tax Invoice OCR Upload", name) else frappe.db.get_value("Tax Invoice OCR Upload", {"upload_ref": name}, "name")
	if not current:
		return None
	doc = frappe.get_doc("Tax Invoice OCR Upload", current)
	doc.check_permission("read")
	return {**result(doc), "previous_name": name}


@frappe.whitelist()
def upload(file_url: str, direction: str, company: str):
	"""Tax Invoice list > Upload Tax Invoices: one Tax Invoice per uploaded PDF, read in the background (when OCR
	is on)."""
	if direction not in ("Input", "Output"):
		frappe.throw(_("Choose Input or Output."))
	doc = frappe.get_doc(
		{"doctype": "Tax Invoice OCR Upload", "direction": direction, "company": company, "tax_invoice_file": file_url}
	).insert()  # read on insert (see TaxInvoiceOCRUpload.on_update)
	return doc.name


@frappe.whitelist()
def ocr_enabled() -> bool:
	"""For forms: whether tax invoice PDFs are read (the settings are not readable by everyone)."""
	return bool(get_settings().enable_ocr)


@frappe.whitelist()
def test_connection():
	"""Settings > Test Connection: a token from the service account (Google Vision is reachable with it)."""
	frappe.only_for("System Manager")
	google_token(get_settings())
	return _("Connected to Google Cloud.")
