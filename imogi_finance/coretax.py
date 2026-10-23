# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""CoreTax: a month's Faktur Pajak Keluaran as the XML CoreTax imports (Impor Data, TaxInvoiceBulk), as DJP's own
sample and template have it (Sample Faktur PK Template v1.4 / Excel template v1.6.1 of Converter e-Faktur
CoreTax v1.6): one TaxInvoice per Sales Invoice of the month without a tax invoice yet, one GoodService per
line; its Kode Transaksi the invoice's own, else its sales tax template's (a used car's: 05), else the Tax
Profile's (04). CoreTax issues the faktur from it; its PDF then comes back through the Tax Invoice OCR Upload, as an
incoming one does. (Faktur Pajak Masukan need none: CoreTax has them from the sellers, prepopulated.)

The amounts: DPP the line's net amount; DPP Nilai Lain 11/12 of it for code 04 (PPN 12% of it: 11% of the
price), the DPP itself otherwise; PPN the rate of it for codes 01, 04 and 09 (DJP computes those), the
invoice's own PPN shared over its lines for the others (DJP takes another PPN there: besaran tertentu, a
facility). Two decimals, rounded commercially."""

import re
from decimal import ROUND_HALF_UP, Decimal
from xml.sax.saxutils import escape

import frappe
from frappe import _
from frappe.utils import cstr, flt, getdate, strip_html

from imogi_finance import tax_register
from imogi_finance.imogi_finance.doctype.tax_profile.tax_profile import get_tax_profile

# ERPNext's UOM -> CoreTax's unit (the rest: the Tax Profile's default)
UNITS = {
	"unit": "UM.0018", "nos": "UM.0018", "set": "UM.0019", "piece": "UM.0021", "pcs": "UM.0021", "box": "UM.0022",
	"kg": "UM.0003", "kilogram": "UM.0003", "gram": "UM.0004", "litre": "UM.0007", "liter": "UM.0007", "meter": "UM.0013",
	"year": "UM.0023", "month": "UM.0024", "week": "UM.0025", "day": "UM.0026", "hour": "UM.0027", "minute": "UM.0028",
}
# the codes whose PPN DJP computes (the rate of the DPP Nilai Lain)
COMPUTED = ("01", "04", "09")
VAT_RATE = 12


def money(value):
	"""Two decimals, rounded commercially, written as DJP's sample writes them (15000, 2900000.5)."""
	text = f"{Decimal(cstr(flt(value))).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):f}"
	return text.rstrip("0").rstrip(".") if "." in text else text


def digits(value):
	return re.sub(r"\D", "", cstr(value))


def invoices_to_export(company, from_date, to_date, party=None):
	"""The month's Sales Invoices with PPN Keluaran and no tax invoice yet (the VAT Output Register's)."""
	rows = tax_register.vat_rows(company, "Output", from_date, to_date, party)
	return [row["voucher_no"] for row in rows if row["status"] == tax_register.NO_FAKTUR and row["voucher_type"] == "Sales Invoice"]


def build(company, from_date, to_date, party=None):
	"""(the XML, the invoices in it, the problems that keep it from CoreTax: none, or each to fix)"""
	profile = get_tax_profile(company)
	problems = []
	seller = digits(profile.npwp or frappe.get_cached_value("Company", company, "tax_id"))
	if len(seller) != 16:
		problems.append(_("Tax Profile: the company's NPWP (16 digits) is not set."))
	seller_tku = digits(profile.nitku) or (seller + "000000" if seller else "")
	default_code = (profile.coretax_trx_code or "04")[:2]
	default_unit = (profile.coretax_unit or "UM.0018")[:7]
	names = invoices_to_export(company, from_date, to_date, party)
	if not names:
		problems.append(_("No Sales Invoice of the month is waiting for its Faktur Pajak."))
	invoices_xml = []
	for name in names:
		invoice = frappe.get_doc("Sales Invoice", name)
		trx_code = trx_code_of(invoice, default_code)
		buyer, buyer_problems = buyer_of(invoice)
		problems += buyer_problems
		lines, faktur_ppn, invoice_ppn = goods(invoice, trx_code, default_unit)
		# DJP's PPN (codes 01, 04, 09) as the invoice's: else the faktur and the books differ
		if abs(faktur_ppn - invoice_ppn) > 1:
			problems.append(
				_("{0}: Kode Transaksi {1} makes its PPN {2} on the Faktur, the invoice has {3}: choose the code its tax template is meant for (04 for 11% of the price, 05 for a used car's 1.1%) or correct its PPN.").format(
					invoice.name, trx_code, fmt(faktur_ppn), fmt(invoice_ppn)
				)
			)
		invoices_xml.append(
			tag(
				"TaxInvoice",
				[
					tag("TaxInvoiceDate", getdate(invoice.posting_date).isoformat()),
					tag("TaxInvoiceOpt", "Normal"),
					tag("TrxCode", trx_code),
					tag("AddInfo", ""),
					tag("CustomDoc", ""),
					tag("CustomDocMonthYear", ""),
					tag("RefDesc", invoice.name),
					tag("FacilityStamp", ""),
					tag("SellerIDTKU", seller_tku),
					*buyer,
					tag("ListOfGoodService", lines),
				],
			)
		)
	xml = pretty(
		tag(
			"TaxInvoiceBulk",
			[tag("TIN", seller), tag("ListOfTaxInvoice", invoices_xml)],
			attrs=' xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:noNamespaceSchemaLocation="TaxInvoice.xsd"',
		)
	)
	return xml, names, problems


def pretty(body):
	"""Indented with tabs, as DJP's sample is."""
	from xml.dom import minidom

	lines = minidom.parseString(body).documentElement.toprettyxml(indent="\t").splitlines()
	return '<?xml version="1.0" encoding="utf-8" ?>\n' + "\n".join(line for line in lines if line.strip()) + "\n"


def trx_code_of(invoice, default):
	"""The invoice's transaction code: its own, else its sales tax template's, else the Tax Profile's."""
	code = invoice.get("coretax_trx_code")
	if not code and invoice.taxes_and_charges:
		code = frappe.get_cached_value("Sales Taxes and Charges Template", invoice.taxes_and_charges, "coretax_trx_code")
	return (code or default)[:2]


def buyer_of(invoice):
	"""The buyer's elements: its NPWP (TIN) and NITKU, or its NIK / passport (TIN all zeros, NITKU 000000)."""
	customer = frappe.get_cached_doc("Customer", invoice.customer)
	problems = []
	number = digits(customer.tax_id) if customer.coretax_id_type in ("", None, "TIN", "National ID") else cstr(customer.tax_id).strip()
	id_type = customer.coretax_id_type or ("TIN" if customer.customer_type == "Company" else "National ID")
	label = f"{invoice.name} · {customer.customer_name}"
	if id_type in ("TIN", "National ID") and len(number) != 16:
		problems.append(
			_("{0}: the buyer's {1} (16 digits) is not in its Customer's Tax ID.").format(label, _("NPWP") if id_type == "TIN" else _("NIK"))
		)
	elif not number:
		problems.append(_("{0}: the buyer's document number is not in its Customer's Tax ID.").format(label))
	# (its lines joined with commas: the address block's <br> and line breaks)
	parts = strip_html(re.sub(r"<br\s*/?>|\n", ",", cstr(invoice.address_display))).split(",")
	address = ", ".join(part.strip() for part in parts if part.strip())
	if not address and invoice.customer_address:
		address = strip_html(cstr(frappe.db.get_value("Address", invoice.customer_address, "address_line1")))
	if not address:
		problems.append(_("{0}: the buyer's address is not set (the invoice's Customer Address).").format(label))
	is_tin = id_type == "TIN"
	return (
		[
			tag("BuyerTin", number if is_tin else "0000000000000000"),
			tag("BuyerDocument", id_type),
			tag("BuyerCountry", "IDN"),
			tag("BuyerDocumentNumber", "-" if is_tin else number),
			tag("BuyerName", invoice.customer_name or customer.customer_name),
			tag("BuyerAdress", re.sub(r"\s+", " ", address)),
			tag("BuyerEmail", invoice.contact_email or customer.email_id or ""),
			tag("BuyerIDTKU", (digits(customer.coretax_nitku) or number + "000000") if is_tin else "000000"),
		],
		problems,
	)


def goods(invoice, trx_code, default_unit):
	"""A GoodService per line: its DPP (the net amount), DPP Nilai Lain, PPN; the invoice's PPN shared over its
	lines where DJP takes the invoice's own (not codes 01, 04, 09)."""
	output_account = get_tax_profile(invoice.company).ppn_output_account
	invoice_ppn = sum(flt(tax.base_tax_amount_after_discount_amount) for tax in invoice.taxes if tax.account_head == output_account)
	net_total = flt(invoice.base_net_total) or 1
	lines, faktur_ppn = [], 0
	for item in invoice.items:
		tax_base = money(item.base_net_amount)
		other_base = money(flt(item.base_net_amount) * 11 / 12) if trx_code == "04" else tax_base
		vat = money(flt(money(flt(item.base_net_amount) * 11 / 12) if trx_code == "04" else item.base_net_amount) * VAT_RATE / 100) if trx_code in COMPUTED else money(invoice_ppn * flt(item.base_net_amount) / net_total)
		faktur_ppn += flt(vat)
		is_goods = frappe.get_cached_value("Item", item.item_code, "is_stock_item") if item.item_code else 0
		lines.append(
			tag(
				"GoodService",
				[
					tag("Opt", "A" if is_goods else "B"),
					tag("Code", "000000"),
					tag("Name", item.item_name or item.item_code),
					tag("Unit", UNITS.get(cstr(item.uom).strip().lower(), default_unit)),
					tag("Price", money(item.base_net_rate)),
					tag("Qty", money(item.qty)),
					tag("TotalDiscount", money(0)),
					tag("TaxBase", tax_base),
					tag("OtherTaxBase", other_base),
					tag("VATRate", VAT_RATE),
					tag("VAT", vat),
					tag("STLGRate", 0),
					tag("STLG", money(0)),
				],
			)
		)
	return lines, faktur_ppn, invoice_ppn


def fmt(value):
	return frappe.format_value(value, {"fieldtype": "Currency"})


def tag(name, content, attrs=""):
	if isinstance(content, list):
		inner = "".join(content)
		return f"<{name}{attrs}>{inner}</{name}>"
	text = escape(cstr(content))
	return f"<{name}{attrs}>{text}</{name}>" if text else f"<{name}{attrs}/>"


@frappe.whitelist()
def check_output_xml(company: str, from_date: str, to_date: str, party: str | None = None) -> dict:
	"""For the VAT Output Register: the invoices the XML would hold and what keeps it from CoreTax."""
	frappe.has_permission("Sales Invoice", "read", throw=True)
	_xml, names, problems = build(company, from_date, to_date, party)
	return {"invoices": names, "problems": problems}


@frappe.whitelist()
def download_output_xml(company: str, from_date: str, to_date: str, party: str | None = None):
	"""The month's Faktur Pajak Keluaran XML, for CoreTax's Impor Data (refused while a problem is left)."""
	frappe.has_permission("Sales Invoice", "read", throw=True)
	xml, _names, problems = build(company, from_date, to_date, party)
	if problems:
		frappe.throw("<br>".join(problems), title=_("Not Ready for CoreTax"))
	abbr = frappe.get_cached_value("Company", company, "abbr")
	frappe.response["filename"] = f"faktur-keluaran-{abbr}-{getdate(from_date).strftime('%Y-%m')}.xml"
	frappe.response["filecontent"] = xml.encode("utf-8")
	frappe.response["type"] = "download"
