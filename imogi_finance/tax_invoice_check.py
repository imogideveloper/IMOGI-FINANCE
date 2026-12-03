"""The Tax Invoice (Faktur Pajak) of a document: Expense Request, purchase request (Request for Quotation),
Purchase Invoice (input, a supplier's) and Sales Invoice (output, ours). Each has the same fields (its Tax
tab): the PDF, number and date, and the tax invoice's DPP / PPN / NPWP checked against the document's own
(Matched / Mismatch); one number is claimed by one document only (a Purchase Invoice made from an Expense
Request shares the request's; one made from a purchase request's Purchase Order, the purchase request's).
"""

import re

import frappe
from frappe import _
from frappe.utils import flt

# document -> its DPP, PPN and the NPWP of the other party, to check the tax invoice against
DOCUMENTS = {
	"Expense Request": {"dpp": "total", "ppn": "total_ppn", "npwp": "supplier_tax_id", "direction": "Input"},
	# the PPN at the rate (the taxes added less a PPN Rounding, set before the check: set_ppn_summary)
	"Purchase Invoice": {"dpp": "base_net_total", "ppn": "ppn_amount", "npwp": "tax_id", "direction": "Input"},
	"Sales Invoice": {"dpp": "base_net_total", "ppn": "base_total_taxes_and_charges", "npwp": "tax_id", "direction": "Output"},
	"Request for Quotation": {"dpp": "total", "ppn": "ppn_amount", "npwp": "vendor_tax_id", "direction": "Input"},
}
FIELDS = ("tax_invoice_file", "tax_invoice_no", "tax_invoice_date", "fp_dpp", "fp_harga_jual", "fp_ppn", "fp_npwp", "tax_invoice_status", "tax_invoice")
TOLERANCE = 1  # rupiah, rounding


def digits(value):
	return re.sub(r"\D", "", value or "")


def npwp_key(value):
	"""An NPWP comparable in both its forms: the 16-digit one of a company (Coretax) is the 15-digit one with a 0
	in front (01.657.313.1-054.000 = 0016573131054000)."""
	number = digits(value)
	return number[1:] if len(number) == 16 and number.startswith("0") else number


def status(doc):
	"""Matched / Mismatch of the tax invoice's figures (those given) against the document's; None while none is."""
	fields = DOCUMENTS[doc.doctype]
	checks = []
	# the transaction's value: Harga Jual (less Potongan / Uang Muka), the DPP being less with DPP Nilai Lain
	own = flt(doc.get(fields["dpp"]))
	value = flt(doc.get("fp_harga_jual")) or flt(doc.fp_dpp)
	if value:
		checks.append(abs(value - own) <= TOLERANCE)
	# DPP Nilai Lain (the tax invoice's DPP below its Harga Jual): 11/12 of the value
	if flt(doc.fp_dpp) and flt(doc.get("fp_harga_jual")) and abs(flt(doc.fp_dpp) - flt(doc.fp_harga_jual)) > TOLERANCE:
		checks.append(abs(flt(doc.fp_dpp) - round(own * 11 / 12)) <= TOLERANCE)
	if flt(doc.fp_ppn):
		# the document's PPN with its PPN Rounding (an Expense Request's) is the tax invoice's
		checks.append(abs(flt(doc.fp_ppn) - flt(doc.get(fields["ppn"])) - flt(doc.get("ppn_rounding"))) <= TOLERANCE)
	if not checks:
		return None
	return "Matched" if all(checks) else "Mismatch"


def validate(doc, method=None):
	"""On save: the check, and a warning for a number another document claims (refused on submit, see
	before_submit). An Expense Request without PPN has no tax invoice."""
	if doc.doctype == "Expense Request" and not doc.ppn_template:
		# a tax invoice chosen means PPN: said, not dropped without a word
		if doc.get("tax_invoice"):
			frappe.throw(
				_("Choose the PPN: a request with a tax invoice has PPN. Or clear the Tax Invoice No."),
				title=_("PPN Missing"),
			)
		for field in FIELDS:
			doc.set(field, None)
		return
	doc.tax_invoice_no = re.sub(r"\s+", "", doc.tax_invoice_no or "") or None
	take_from_upload(doc)
	doc.tax_invoice_status = status(doc)
	if doc.tax_invoice_no and (other := claimed_by(doc)):
		frappe.msgprint(
			_("Tax Invoice {0} is on {1} {2} already.").format(frappe.bold(doc.tax_invoice_no), _(other[0]), frappe.bold(other[1])),
			indicator="orange",
			alert=True,
		)


def ppn_row(invoice):
	"""The PPN row of a Purchase Invoice and its rate: the row on the account of its template's PPN (on the net
	total, added), else its own first such row; (None, 0) without one."""
	template_row = None
	if invoice.get("taxes_and_charges"):
		template_row = frappe.db.get_value(
			"Purchase Taxes and Charges",
			{"parenttype": "Purchase Taxes and Charges Template", "parent": invoice.taxes_and_charges,
				"charge_type": "On Net Total", "add_deduct_tax": ["!=", "Deduct"]},
			["account_head", "rate"],
			as_dict=True,
			order_by="idx",
		)
	for row in invoice.get("taxes") or []:
		if row.add_deduct_tax == "Deduct":
			continue
		if template_row and row.account_head == template_row.account_head:
			return row, flt(template_row.rate)
		if not template_row and row.charge_type == "On Net Total":
			return row, flt(row.rate)
	return None, 0


def apply_ppn_rounding(invoice, method=None):
	"""A Purchase Invoice (draft) with its tax invoice: its PPN Rounding, the tax invoice's PPN less the rate's
	(within Max PPN Rounding, as the Expense Request's), on its PPN row, which then holds the tax invoice's PPN
	(a fixed amount: ERPNext takes no second row on the same account), said in its description; back at the
	rate without one. Whichever document the tax invoice came from (Expense Request, purchase request) or none."""
	from imogi_finance.imogi_finance.doctype.expense_request.expense_request import ppn_rounding

	if invoice.docstatus != 0:
		return
	row, rate = ppn_row(invoice)
	if not row:
		invoice.ppn_rounding = 0
		return
	if invoice.get("tax_invoice"):
		take_from_upload(invoice)
	invoice.calculate_taxes_and_totals()
	precision = row.precision("tax_amount")
	at_rate = flt(row.tax_amount) if row.charge_type == "On Net Total" else flt(flt(invoice.net_total) * rate / 100, precision)
	rounding = ppn_rounding(invoice.get("tax_invoice") and invoice.get("fp_ppn"), at_rate, precision)
	description = (row.description or row.account_head).split(" + PPN Rounding")[0]
	if rounding:
		row.description = _("{0} + PPN Rounding {1} (Tax Invoice {2})").format(
			description, frappe.format_value(rounding, {"fieldtype": "Currency"}), invoice.get("tax_invoice_no")
		)
		row.charge_type = "Actual"
		row.rate = 0
		row.tax_amount = flt(at_rate + rounding, precision)
	elif row.charge_type == "Actual" and rate:
		# a rounding no more (the tax invoice changed or cleared): on the net total at its rate again
		row.description = description
		row.charge_type = "On Net Total"
		row.rate = rate
	invoice.ppn_rounding = rounding
	invoice.calculate_taxes_and_totals()


def before_submit(doc, method=None):
	# a Purchase Invoice with PPN: its tax invoice (an Expense Request's or a purchase request's may have none:
	# chosen here, once it has come); not a return (a debit note)
	if (
		doc.doctype == "Purchase Invoice"
		and not doc.get("is_return")
		and not doc.get("tax_invoice")
		and frappe.db.get_single_value("Tax Invoice OCR Settings", "require_tax_invoice_on_purchase")
	):
		row, _rate = ppn_row(doc)
		if row and flt(row.tax_amount):
			frappe.throw(
				_("Choose the Tax Invoice No: a purchase invoice with PPN needs its tax invoice (Faktur Pajak) to be submitted."),
				frappe.MandatoryError,
				title=_("Tax Invoice Missing"),
			)
	if doc.tax_invoice_no and (other := claimed_by(doc, submitted_only=True)):
		frappe.throw(
			_("Tax Invoice {0} is claimed on {1} {2} already.").format(frappe.bold(doc.tax_invoice_no), _(other[0]), frappe.bold(other[1])),
			title=_("Tax Invoice Used"),
		)


def claimed_by(doc, submitted_only=False):
	"""(doctype, name) of another document with the same tax invoice number, if any: not cancelled (or
	submitted), not rejected; a Purchase Invoice and the Expense Request it was made from are one claim."""
	related = {(doc.doctype, doc.name)}
	if doc.doctype == "Purchase Invoice" and doc.get("expense_request"):
		related.add(("Expense Request", doc.expense_request))
	if doc.doctype == "Expense Request":
		related.update(("Purchase Invoice", name) for name in frappe.get_all("Purchase Invoice", {"expense_request": doc.name}, pluck="name"))
	# a purchase request and the invoices of its Purchase Orders
	request = doc.name if doc.doctype == "Request for Quotation" else purchase_request_of(doc) if doc.doctype == "Purchase Invoice" else None
	if request:
		related.add(("Request for Quotation", request))
		related.update(("Purchase Invoice", name) for name in invoices_of_request(request))
	for doctype in DOCUMENTS:
		filters = {"tax_invoice_no": doc.tax_invoice_no, "docstatus": 1 if submitted_only else ["<", 2]}
		if doctype == "Expense Request":
			filters["status"] = ["!=", "Rejected"]
		for name in frappe.get_all(doctype, filters=filters, pluck="name"):
			if (doctype, name) not in related:
				return doctype, name
	return None


def purchase_request_of(invoice):
	"""The purchase request (Request for Quotation) of a Purchase Invoice: of the Purchase Order of its lines."""
	orders = {row.purchase_order for row in invoice.get("items") or [] if row.get("purchase_order")}
	for order in orders:
		if request := frappe.db.get_value("Purchase Order", order, "request_for_quotation"):
			return request
	return None


def invoices_of_request(request):
	orders = frappe.get_all("Purchase Order", {"request_for_quotation": request}, pluck="name")
	if not orders:
		return []
	return frappe.get_all("Purchase Invoice Item", {"purchase_order": ["in", orders], "parenttype": "Purchase Invoice"}, pluck="parent", distinct=True)


def take_from_purchase_request(doc, method=None):
	"""A new Purchase Invoice made from a purchase request's Purchase Order: the request's tax invoice (one claim,
	see claimed_by), unless it has its own."""
	if not doc.is_new() or doc.get("tax_invoice") or doc.get("tax_invoice_no"):
		return
	request = purchase_request_of(doc)
	if request and frappe.db.get_value("Request for Quotation", request, "tax_invoice"):
		copy(frappe.get_doc("Request for Quotation", request), doc)


def copy(source, target):
	"""The tax invoice of a document onto the one made from it (Expense Request -> Purchase Invoice)."""
	for field in FIELDS:
		target.set(field, source.get(field))


def take_from_upload(doc):
	"""The tax invoice chosen (Tax Invoice OCR Upload): its number, date, file and figures, as the register has
	them (corrected there); none chosen, none."""
	upload = (
		frappe.db.get_value(
			"Tax Invoice OCR Upload",
			doc.tax_invoice,
			["name", "fp_no", "fp_date", "npwp", "dpp", "ppn", "harga_jual", "potongan_harga", "uang_muka", "tax_invoice_file", "verification_status"],
			as_dict=True,
		)
		if doc.get("tax_invoice")
		else None
	)
	if upload and upload.verification_status == "Rejected":
		frappe.throw(_("Tax Invoice {0} is rejected.").format(frappe.bold(upload.fp_no or upload.name)))
	if not upload:
		doc.tax_invoice = None
	values = upload or {}
	doc.tax_invoice_no = values.get("fp_no")
	doc.tax_invoice_date = values.get("fp_date")
	doc.fp_npwp = values.get("npwp")
	doc.fp_dpp = values.get("dpp")
	doc.fp_harga_jual = (
		flt(values.get("harga_jual")) - flt(values.get("potongan_harga")) - flt(values.get("uang_muka"))
		if flt(values.get("harga_jual"))
		else values.get("dpp")
	)
	doc.fp_ppn = values.get("ppn")
	if upload and upload.tax_invoice_file:
		doc.tax_invoice_file = upload.tax_invoice_file


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def tax_invoice_query(doctype, txt, searchfield, start, page_len, filters):
	"""Tax Invoice No of a document: the uploaded tax invoices of its party (the supplier's NPWP for an input,
	the customer's for an output; all of them when the party has none), of its company, read, not rejected and
	not used by another document; newest first, with their date, DPP, PPN and verification."""
	filters = frappe._dict(filters or {})
	upload = frappe.qb.DocType("Tax Invoice OCR Upload")
	query = (
		frappe.qb.from_(upload)
		.select(upload.name, upload.fp_date, upload.party_name, upload.dpp, upload.ppn, upload.verification_status, upload.npwp)
		.where(upload.direction == (filters.direction or "Input"))
		.where(upload.verification_status != "Rejected")
		.where(upload.fp_no.isnotnull())
		.where(
			(upload.fp_status == "Available")
			| ((upload.reference_doctype == filters.reference_doctype) & (upload.reference_name == filters.reference_name))
		)
		.where(upload.name.like(f"%{txt}%") | upload.party_name.like(f"%{txt}%"))
		.orderby(upload.fp_date, order=frappe.qb.desc)
		.limit(500)
	)
	if filters.company:
		query = query.where(upload.company == filters.company)
	rows = query.run(as_dict=True)
	key = npwp_key(filters.npwp)
	if key:
		rows = [row for row in rows if npwp_key(row.npwp) == key]
	money = lambda value: frappe.utils.fmt_money(value, precision=0, currency=frappe.db.get_default("currency"))
	return [
		(
			row.name,
			" · ".join(
				filter(
					None,
					[
						frappe.utils.formatdate(row.fp_date) if row.fp_date else None,
						row.party_name,
						_("DPP {0}").format(money(row.dpp)),
						_("PPN {0}").format(money(row.ppn)),
						_(row.verification_status),
					],
				)
			),
		)
		for row in rows[int(start) : int(start) + int(page_len)]
	]


def sync_upload(doc, method=None):
	"""Saved / cancelled / deleted: the FP Status and Used In of the uploads of its number (and of the one it
	had before)."""
	from imogi_finance.imogi_finance.doctype.tax_invoice_ocr_upload.tax_invoice_ocr_upload import refresh_used_in

	uploads = {doc.get("tax_invoice")}
	before = doc.get_doc_before_save() if hasattr(doc, "get_doc_before_save") else None
	if before:
		uploads.add(before.get("tax_invoice"))
	for name in filter(None, uploads):
		refresh_used_in(name=name)
