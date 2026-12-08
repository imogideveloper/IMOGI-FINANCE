# Copyright (c) 2026, Imogi and contributors
"""The POS receipt: which branding a sale prints under, and the format that prints it.

An outlet sells one product line (its POS Profile lists the item-code prefixes it is
allowed to sell), so the logo and wording on the receipt follow that prefix — DS/DSC
prints as Dirnosaurus, PLT as Pecel Lele Tobrut. Each prefix is one IMOGI Receipt
Branding record, which is where the logo is uploaded.

The Print Format lives as a database record rather than a file: the HTML below is its
single source of truth, and ensure_receipt_print_format() pushes it on every migrate,
so editing this module is what changes the receipt.
"""

from __future__ import annotations

import os

import frappe
from frappe.utils import cint

PRINT_FORMAT_NAME = "IMOGI Struk"


def _prefix_of(item_code: str) -> str:
	return (item_code or "").split("-")[0].upper()


def resolve_branding(doc) -> dict:
	"""The branding record for this sale, as a plain dict the template can read.

	The POS Profile's own prefix list wins when it names exactly one line — that is the
	outlet's identity and does not shift with what happens to be in the basket. Only a
	profile selling several lines falls back to reading the items themselves.
	"""
	candidates: list[str] = []

	if doc.get("pos_profile"):
		configured = frappe.db.get_value("POS Profile", doc.pos_profile, "imogi_item_prefixes") or ""
		configured = [p.strip().upper() for p in configured.replace("\n", ",").split(",") if p.strip()]
		# An entry naming one whole item (a promo admitted by code, see pos_variant._code_matches) is
		# not the outlet's identity. Without this, adding a promo to a single-brand outlet would make
		# its list two entries long and quietly stop its receipts carrying that brand.
		configured = [p for p in configured if not frappe.db.exists("Item", p)]
		if len(configured) == 1:
			candidates = configured

	if not candidates:
		seen = []
		for row in doc.get("items") or []:
			prefix = _prefix_of(row.get("item_code"))
			if prefix and prefix not in seen:
				seen.append(prefix)
		candidates = seen

	for prefix in candidates:
		branding = frappe.db.get_value(
			"IMOGI Receipt Branding",
			{"prefix": prefix, "disabled": 0},
			["prefix", "brand_name", "logo", "logo_height_mm", "paper_width", "header_note", "footer_note"],
			as_dict=True,
		)
		if branding:
			return branding

	# nothing configured yet: fall back to the company so a receipt still prints
	return frappe._dict(
		{
			"prefix": candidates[0] if candidates else "",
			"brand_name": doc.get("company") or "",
			"logo": None,
			"logo_height_mm": 0,
			"paper_width": "80mm",
			"header_note": "",
			"footer_note": "",
		}
	)


def _logo_path(url: str | None) -> str | None:
	if not url:
		return None
	if url.startswith("/private/files/"):
		return frappe.get_site_path("private", "files", url.split("/private/files/", 1)[1])
	if url.startswith("/files/"):
		return frappe.get_site_path("public", "files", url.split("/files/", 1)[1])
	return None


def logo_crop(url: str | None) -> dict | None:
	"""Where the artwork actually sits inside the logo file, as fractions of its height.

	A logo exported on a square canvas can be mostly transparent padding — Logo Dirno is
	567x567 with only 454x190 of drawing in it — so sizing by the file's height leaves a
	third of the receipt blank above and below. The template crops to this box instead.
	Measured once per file and cached against its mtime.
	"""
	path = _logo_path(url)
	if not path or not os.path.exists(path):
		return None

	key = f"imf_logo_crop::{path}::{os.path.getmtime(path)}"
	cached = frappe.cache().get_value(key)
	if cached is not None:
		return cached or None

	crop = None
	try:
		from PIL import Image

		with Image.open(path) as image:
			box = image.convert("RGBA").getbbox()
			_width, height = image.size
		if box and height:
			crop = {"top": box[1] / height, "height": (box[3] - box[1]) / height}
	except Exception:
		# an unreadable logo must never stop a receipt from printing
		crop = None

	frappe.cache().set_value(key, crop or {})
	return crop


def logo_metrics(brand) -> dict | None:
	"""Turn "Tinggi Logo" into what the template needs, treating it as the height of the
	visible artwork rather than of the file's canvas.

	A padded logo would otherwise shrink the moment cropping was switched on: asking for
	48mm of a canvas that is two-thirds empty leaves 16mm of drawing. So the canvas is
	scaled up until the artwork measures what was asked for, capped at the paper width so
	it can never overflow.
	"""
	wanted = cint(brand.get("logo_height_mm"))
	if not wanted:
		return None

	paper = 48 if brand.get("paper_width") == "58mm" else 72
	crop = brand.get("logo_crop")

	if not crop or crop["height"] >= 0.95:
		return {"canvas": min(wanted, paper), "box": None, "shift": 0}

	canvas = min(wanted / crop["height"], paper)
	return {
		"canvas": round(canvas, 2),
		"box": round(canvas * crop["height"], 2),
		"shift": round(canvas * crop["top"], 2),
	}


def imf_struk(doc):
	"""Jinja entry point (registered in hooks) — everything the receipt needs besides doc.

	resolve_branding stays about branding; the cashier's name is looked up here because
	doc.owner is a login id and a receipt should name the person.
	"""
	brand = frappe._dict(resolve_branding(doc))
	brand.logo_crop = logo_crop(brand.get("logo"))
	brand.logo_metrics = logo_metrics(brand)
	owner = doc.get("owner")
	brand.cashier = (owner and frappe.db.get_value("User", owner, "full_name")) or owner or ""
	return brand


def imf_jam(value) -> str:
	"""HH:MM from a posting_time.

	It arrives as a timedelta whose seconds are not zero-padded ("22:54:4.870936"), so
	slicing the string gives a broken clock — parse the parts instead. A receipt does
	not need the seconds.
	"""
	parts = str(value or "").split(".")[0].split(":")
	if len(parts) < 2:
		return str(value or "")
	try:
		return f"{int(parts[0]):02d}:{int(parts[1]):02d}"
	except ValueError:
		return str(value or "")


RECEIPT_HTML = """
{%- set brand = imf_struk(doc) -%}
{%- set width = 72 if brand.paper_width != "58mm" else 48 -%}
{%- macro rp(v) -%}{{ "{:,.0f}".format(v or 0).replace(",", ".") }}{%- endmacro -%}
<div class="struk" style="width: {{ width }}mm">

	{%- set has_logo = brand.logo and brand.logo_height_mm -%}
	<div class="struk-brand">
		{% if has_logo %}
			{%- set m = brand.logo_metrics -%}
			{% if m and m.box %}
				<div class="struk-logo-box" style="height: {{ m.box }}mm">
					<img class="struk-logo" src="{{ brand.logo }}"
						style="max-height: {{ m.canvas }}mm; margin-top: -{{ m.shift }}mm" />
				</div>
			{% else %}
				<img class="struk-logo" src="{{ brand.logo }}" style="max-height: {{ (m.canvas if m else brand.logo_height_mm) }}mm" />
			{% endif %}
		{% else %}
			<div class="struk-name">{{ brand.brand_name }}</div>
		{% endif %}
		{% if brand.header_note %}<div class="struk-sub">{{ brand.header_note }}</div>{% endif %}
	</div>

	<div class="rule-dash"></div>

	<div class="struk-when">
		<span>{{ imf_tanggal(doc.posting_date) }}</span>
		<span>{{ imf_jam(doc.posting_time) }}</span>
	</div>
	<div class="struk-no">{{ doc.name }}</div>

	<table class="struk-meta">
		<tr><td>Kasir</td><td>{{ brand.cashier }}</td></tr>
		<tr><td>Pelanggan</td><td>{{ doc.customer_name or doc.customer }}</td></tr>
	</table>

	<div class="rule-solid"></div>

	<table class="struk-items">
		{% for row in doc.items %}
		<tr>
			<td colspan="2" class="item-name">{{ row.item_name }}</td>
		</tr>
		<tr>
			<td class="item-calc">{{ "{:g}".format(row.qty) }} &times; {{ rp(row.rate) }}</td>
			<td class="num item-amt">{{ rp(row.amount) }}</td>
		</tr>
		{% endfor %}
	</table>

	<div class="rule-dash"></div>

	<table class="struk-sum">
		<tr><td>Subtotal</td><td class="num">{{ rp(doc.net_total) }}</td></tr>
		{% if doc.discount_amount %}
		<tr><td>Diskon</td><td class="num">&minus;{{ rp(doc.discount_amount) }}</td></tr>
		{% endif %}
		{% for tax in doc.taxes %}
			{% if tax.tax_amount %}
			<tr><td>{{ tax.description }}</td><td class="num">{{ rp(tax.tax_amount) }}</td></tr>
			{% endif %}
		{% endfor %}
	</table>

	<div class="rule-double"></div>
	<table class="struk-total">
		<tr>
			<td>TOTAL</td>
			<td class="num">{{ rp(doc.rounded_total or doc.grand_total) }}</td>
		</tr>
	</table>
	<div class="rule-double"></div>

	<table class="struk-sum">
		{% for pay in doc.payments %}
		<tr><td>{{ pay.mode_of_payment }}</td><td class="num">{{ rp(pay.amount) }}</td></tr>
		{% endfor %}
		{% if doc.change_amount %}
		<tr class="struk-change"><td>Kembali</td><td class="num">{{ rp(doc.change_amount) }}</td></tr>
		{% endif %}
	</table>

	{% if brand.footer_note %}
		<div class="struk-foot">{{ brand.footer_note }}</div>
	{% endif %}
</div>
"""

RECEIPT_CSS = """
/* Thermal paper is black-on-white only and Chrome prints with "Background graphics"
   off by default, so every emphasis here is weight, size or a border — never a fill
   and never a light grey, which would come out faint or vanish entirely. */
.struk {
	margin: 0 auto;
	color: #000;
	font-family: -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
	font-size: 11px;
	line-height: 1.4;
	font-variant-numeric: tabular-nums;
}
.struk table { width: 100%; border-collapse: collapse; }
.struk td { padding: 0; vertical-align: top; }
.struk .num { text-align: right; white-space: nowrap; }

.struk-brand { text-align: center; padding-bottom: 2px; }
.struk-logo {
	display: block; margin: 0 auto;
	max-width: 100%; width: auto; height: auto;
}
.struk-logo-box { overflow: hidden; width: fit-content; margin: 0 auto 4px; }
.struk-name {
	font-size: 15px; font-weight: 700;
	letter-spacing: 1.4px; text-transform: uppercase;
}
.struk-sub { font-size: 9px; line-height: 1.35; margin-top: 2px; white-space: pre-line; }

.rule-dash { border-top: 1px dashed #000; margin: 6px 0; }
.rule-solid { border-top: 1px solid #000; margin: 6px 0; }
.rule-double { border-top: 3px double #000; margin: 6px 0; }

.struk-when { display: flex; justify-content: space-between; font-size: 10px; }
.struk-no { font-size: 10px; letter-spacing: .3px; margin-bottom: 4px; }
.struk-meta { font-size: 10px; }
.struk-meta td:first-child { width: 34%; }

.struk-items .item-name {
	font-size: 11px; font-weight: 700;
	padding-top: 6px; line-height: 1.3;
}
.struk-items .item-calc { font-size: 10px; padding-left: 8px; }
.struk-items .item-amt { font-weight: 600; }

.struk-sum { font-size: 10.5px; }
.struk-sum td { padding: 1px 0; }
.struk-change td { font-weight: 600; }

.struk-total td {
	font-size: 15px; font-weight: 700;
	letter-spacing: .5px; padding: 1px 0;
}

.struk-foot {
	text-align: center; font-size: 10px; line-height: 1.45;
	white-space: pre-line; margin-top: 10px;
}
"""


def ensure_receipt_print_format():
	"""Create or refresh the receipt Print Format from the HTML above."""
	values = {
		"doc_type": "Sales Invoice",
		"print_format_type": "Jinja",
		"standard": "No",
		"module": "Imogi Finance",
		"custom_format": 1,
		"disabled": 0,
		"print_format_builder": 0,
		"html": RECEIPT_HTML,
		"css": RECEIPT_CSS,
		"margin_top": 2,
		"margin_bottom": 2,
		"margin_left": 2,
		"margin_right": 2,
	}

	if frappe.db.exists("Print Format", PRINT_FORMAT_NAME):
		doc = frappe.get_doc("Print Format", PRINT_FORMAT_NAME)
		changed = [key for key, value in values.items() if doc.get(key) != value]
		if not changed:
			return
		doc.update(values)
		doc.save(ignore_permissions=True)
		return

	doc = frappe.new_doc("Print Format")
	doc.name = PRINT_FORMAT_NAME
	doc.update(values)
	doc.insert(ignore_permissions=True)


def ensure_branding_rows():
	"""Seed one branding row per item-code prefix already in use, once."""
	from imogi_finance.pos_variant import get_item_code_prefixes

	for row in get_item_code_prefixes():
		prefix = row["prefix"]
		if frappe.db.exists("IMOGI Receipt Branding", prefix):
			continue
		doc = frappe.new_doc("IMOGI Receipt Branding")
		doc.prefix = prefix
		doc.brand_name = prefix
		doc.paper_width = "80mm"
		doc.logo_height_mm = 14
		doc.footer_note = "Terima kasih atas kunjungan Anda"
		doc.insert(ignore_permissions=True)
