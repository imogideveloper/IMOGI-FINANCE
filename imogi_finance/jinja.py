# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""Print helpers (hooks.py jinja): Indonesian amounts in words and dates, and what a Customer Receipt's print shows
— its city and date, its amount in words, the account to transfer to, its signer and its materai."""

import frappe
from frappe.utils import flt, getdate

MONTHS = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]
UNITS = ["", "Satu", "Dua", "Tiga", "Empat", "Lima", "Enam", "Tujuh", "Delapan", "Sembilan", "Sepuluh", "Sebelas"]


def imf_tanggal(date):
	"""A date in Indonesian: "23 Oktober 2026"."""
	if not date:
		return ""
	date = getdate(date)
	return f"{date.day} {MONTHS[date.month - 1]} {date.year}"


def _words(n):
	if n < 12:
		return UNITS[n]
	if n < 20:
		return f"{UNITS[n - 10]} Belas"
	if n < 100:
		return f"{UNITS[n // 10]} Puluh {_words(n % 10)}".strip()
	if n < 200:
		return f"Seratus {_words(n - 100)}".strip()
	if n < 1000:
		return f"{UNITS[n // 100]} Ratus {_words(n % 100)}".strip()
	if n < 2000:
		return f"Seribu {_words(n - 1000)}".strip()
	for size, name in ((10**12, "Triliun"), (10**9, "Miliar"), (10**6, "Juta"), (10**3, "Ribu")):
		if n >= size:
			return f"{_words(n // size)} {name} {_words(n % size)}".strip()
	return ""


def imf_terbilang(amount, currency="Rupiah"):
	"""An amount in Indonesian words: 166500000 -> "Seratus Enam Puluh Enam Juta Lima Ratus Ribu Rupiah" (sen, if
	any, added: "... Rupiah Lima Puluh Sen")."""
	amount = round(flt(amount), 2)
	whole, cents = int(amount), round((amount - int(amount)) * 100)
	words = f"{_words(whole) or 'Nol'} {currency}"
	if cents:
		words += f" {_words(cents)} Sen"
	return words


def imf_receipt_print(doc):
	"""A Customer Receipt's print: the company's name and city, the amount in words, the account a transfer goes to
	(Customer Receipt Settings: Pay To; its bank, number and holder), the signer, and its materai (physical: a box to
	stick it in; e-materai: its image and serial number, or a note that it is not recorded yet)."""
	conf = frappe.get_cached_doc("Customer Receipt Settings")
	company = frappe.get_cached_doc("Company", doc.company)
	city = None
	from erpnext.setup.doctype.company.company import get_default_company_address

	address = get_default_company_address(doc.company)
	if address:
		city = frappe.db.get_value("Address", address, "city")
	bank = None
	if conf.letter_bank_account:
		account = frappe.db.get_value("Bank Account", conf.letter_bank_account, ["bank", "bank_account_no", "account_name"], as_dict=True)
		if account:
			bank = frappe._dict(bank=account.bank, number=account.bank_account_no, holder=company.company_name)
	return frappe._dict(
		company=company.company_name,
		currency=company.default_currency,
		city=city or "Jakarta",
		date=imf_tanggal(doc.posting_date),
		due=imf_tanggal(doc.due_date) if doc.due_date else "",
		words=imf_terbilang(doc.total_amount),
		bank=bank,
		signer=conf.signer_name or "",
		signer_title=conf.signer_title or "Kasir",
		stamp=doc.stamp_type if doc.stamp_required else "",
		# (its look: Customer Receipt Settings > Receipt Print; an e-materai without its own image, the settings')
		title=conf.receipt_title or "KUITANSI TAGIHAN",
		logo=conf.receipt_logo,
		note=conf.receipt_note or "",
		stamp_image=doc.stamp_image or (conf.stamp_image if doc.stamp_serial else None),
	)


def imf_payment_letter(doc):
	"""A Sales Invoice's payment letter ("Permintaan Pembayaran melalui Transfer", to the customer): the Letter
	Template of its branch (its invoice's cost center's, Customer Receipt Settings), else the settings' template, else
	one for no branch, else a plain one; its body rendered with the invoice's details and the account to transfer to
	(Customer Receipt Settings: Pay To)."""
	from imogi_finance.customer_receipt import branch_of

	conf = frappe.get_cached_doc("Customer Receipt Settings")
	branches = branch_of(doc.doctype, doc.name) if doc.name else set()
	branch = sorted(branches)[0] if branches else conf.default_branch
	template = None
	if branch:
		template = frappe.get_all("Letter Template", {"branch": branch, "disabled": 0}, pluck="name", order_by="is_default desc, modified desc", limit=1)
	if not template and conf.default_letter_template:
		template = [conf.default_letter_template]
	if not template:
		template = frappe.get_all("Letter Template", {"branch": ["is", "not set"], "disabled": 0}, pluck="name", order_by="is_default desc, modified desc", limit=1)
	template = frappe.get_cached_doc("Letter Template", template[0]) if template else None

	company = frappe.get_cached_doc("Company", doc.company)
	account = frappe._dict()
	if conf.letter_bank_account:
		account = frappe.db.get_value("Bank Account", conf.letter_bank_account, ["bank", "bank_account_no"], as_dict=True) or frappe._dict()
	amount = doc.outstanding_amount if doc.get("outstanding_amount") is not None and doc.docstatus == 1 else doc.grand_total
	context = {
		"doc": doc,
		"customer": doc.customer_name or doc.customer,
		"invoice": doc.name,
		"invoice_date": imf_tanggal(doc.posting_date),
		"due_date": imf_tanggal(doc.due_date) if doc.get("due_date") else "",
		"amount": frappe.utils.fmt_money(amount, precision=0, currency=doc.currency),
		"amount_words": imf_terbilang(amount),
		"bank": account.bank or "",
		"account_no": account.bank_account_no or "",
		"account_holder": company.company_name,
		"company": company.company_name,
		"branch": branch or "",
	}
	body = frappe.render_template(template.body, context) if template else frappe.render_template(PLAIN_LETTER, context)
	return frappe._dict(
		context,
		subject=(template.subject if template else "") or "Permintaan Pembayaran melalui Transfer",
		body=body,
		header_image=template.header_image if template else None,
		footer_image=template.footer_image if template else None,
		signer=conf.signer_name or "",
		signer_title=conf.signer_title or "",
		date=imf_tanggal(frappe.utils.today()),
		city=_company_city(doc.company),
	)


def _company_city(company):
	from erpnext.setup.doctype.company.company import get_default_company_address

	address = get_default_company_address(company)
	return (address and frappe.db.get_value("Address", address, "city")) or "Jakarta"


# the letter when no Letter Template is set up (Letter Template's own default is set up by a patch)
PLAIN_LETTER = """<p>Dengan hormat,</p>
<p>Bersama surat ini kami sampaikan tagihan atas faktur <b>{{ invoice }}</b> tanggal {{ invoice_date }} sebesar
<b>{{ amount }}</b> (<i>{{ amount_words }}</i>){% if due_date %}, jatuh tempo {{ due_date }}{% endif %}.</p>
<p>Mohon pembayaran dilakukan melalui transfer ke rekening berikut:</p>
<table class="pl-bank"><tr><td>Bank</td><td>: <b>{{ bank }}</b></td></tr><tr><td>No. Rekening</td><td>: <b>{{ account_no }}</b></td></tr>
<tr><td>Atas Nama</td><td>: <b>{{ account_holder }}</b></td></tr></table>
<p>Mohon cantumkan nomor faktur pada keterangan transfer. Atas perhatian dan kerja samanya kami ucapkan terima kasih.</p>"""


def imf_transfer_print(doc):
	"""A Transfer Application's bank form: its lines by beneficiary (their bank, account, holder, each line and the
	beneficiary's subtotal), the account it is paid from, its total in words, and who prepared and approved it."""
	from frappe.utils import get_fullname

	groups = {}
	for row in doc.items:
		key = (row.party_name or row.party, row.bank, row.account_no)
		group = groups.setdefault(key, frappe._dict(name=key[0], bank=row.bank, account_no=row.account_no, holder=row.account_holder, branch=row.bank_branch, lines=[], total=0))
		group.lines.append(row)
		group.total += flt(row.amount)
	account = frappe.db.get_value("Bank Account", doc.bank_account, ["bank", "bank_account_no", "account_name"], as_dict=True) or frappe._dict()
	conf = frappe.get_cached_doc("Transfer Application Settings")
	approvers = [
		frappe._dict(name=get_fullname(doc.get(f"level_{level}_user")), on=doc.get(f"level_{level}_approved_on"))
		for level in (1, 2, 3) if doc.get(f"level_{level}_user")
	]
	return frappe._dict(
		company=frappe.get_cached_value("Company", doc.company, "company_name"),
		currency=frappe.get_cached_value("Company", doc.company, "default_currency"),
		date=imf_tanggal(doc.posting_date),
		transfer_date=imf_tanggal(doc.transfer_date) if doc.transfer_date else "",
		groups=list(groups.values()),
		words=imf_terbilang(doc.total),
		pay_from=account,
		city=_company_city(doc.company),
		requester=get_fullname(doc.requested_by) if doc.requested_by else "",
		prepared_title=conf.prepared_title or "Finance Staff",
		approvers=approvers,
	)


# a logo is a few KB; past this it is a photograph and does not belong inside every print
LOGO_MAX_BYTES = 256 * 1024


def imf_logo(company: str | None = None) -> str:
	"""The company logo as a data URI, ready to drop into an <img src>.

	The stored URL cannot be relied on: this site's logo is a private file, which wkhtmltopdf has no
	session to fetch (the old Purchase Order PDF carried no image at all), and get_url() builds it as
	http:// because site_config has no host_name -- which a browser on an https page refuses to load.
	Inlining the bytes answers scheme, host and permission at once.

	Returns the stored URL unchanged if the file cannot be read or is too big, so a print never fails
	over its decoration.
	"""
	import base64
	import mimetypes
	import os

	url = frappe.db.get_value("Company", company, "company_logo") if company else None
	if not url:
		return ""

	if url.startswith("/private/files/"):
		path = frappe.get_site_path("private", "files", url.split("/private/files/", 1)[1])
	elif url.startswith("/files/"):
		path = frappe.get_site_path("public", "files", url.split("/files/", 1)[1])
	else:
		return url

	try:
		if os.path.getsize(path) > LOGO_MAX_BYTES:
			return url
		with open(path, "rb") as fh:
			blob = fh.read()
	except OSError:
		# an unreadable logo must never stop a document from printing
		return url

	mime = mimetypes.guess_type(path)[0] or "image/png"
	return "data:%s;base64,%s" % (mime, base64.b64encode(blob).decode("ascii"))
