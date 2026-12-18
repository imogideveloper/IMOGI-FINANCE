# Copyright (c) 2026, Imogi Indonesia and contributors
"""A unit the item has never been given a conversion for.

ERPNext answers 1 when a line's unit is not the item's stock unit and nothing says what it is worth
-- not the item's own UOM table, not a global UOM Conversion Factor -- and it says nothing while
doing it. The line saves, the receipt submits, and the stock ledger takes the number as though the
unit were the stock unit: 40 "PACK 40 GRAM" became 40 grams rather than 1,600.

The two names that cost it were "40 GRAM" and "PACK 40 GRAM". The item had the first and not the
second, and nothing on screen distinguished them.

A unit that genuinely equals the stock unit is still perfectly fine -- say so in the item's UOM
table with a factor of 1. The point is that it then becomes a decision somebody made, rather than a
default nobody saw.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt


def has_conversion(item_code, uom, stock_uom) -> bool:
	"""Whether anything at all defines what one `uom` of this item is worth in `stock_uom`."""
	if not item_code or not uom or not stock_uom or uom == stock_uom:
		return True

	# a variant carries its template's UOM table, which is where ERPNext looks as well
	template = frappe.get_cached_value("Item", item_code, "variant_of")
	owners = [item_code] + ([template] if template else [])
	if frappe.db.exists("UOM Conversion Detail", {"parent": ["in", owners], "uom": uom}):
		return True

	return bool(frappe.db.exists("UOM Conversion Factor", {"from_uom": uom, "to_uom": stock_uom}))


def validate(doc, method=None):
	missing = []
	for row in doc.get("items") or []:
		item_code = row.get("item_code")
		uom = row.get("uom")
		if not item_code or not uom:
			continue
		stock_uom = row.get("stock_uom") or frappe.get_cached_value("Item", item_code, "stock_uom")
		if has_conversion(item_code, uom, stock_uom):
			continue
		missing.append((row.idx, item_code, uom, stock_uom))

	if not missing:
		return

	rows = "".join(
		_("<li>Baris {0}: <b>{1}</b> memakai satuan <b>{2}</b>, tetapi satuan itu belum punya konversi ke <b>{3}</b>.</li>").format(
			idx, frappe.utils.escape_html(item_code), frappe.utils.escape_html(uom),
			frappe.utils.escape_html(stock_uom)
		)
		for idx, item_code, uom, stock_uom in missing
	)
	frappe.throw(
		_("<ul>{0}</ul>").format(rows)
		+ _(
			"<p>Tanpa konversi, sistem menganggap <b>1 satuan beli = 1 satuan stok</b>, dan jumlah yang "
			"masuk ke stok menjadi salah tanpa peringatan apa pun.</p>"
			"<p>Buka Item tersebut &rarr; tab <b>UOM</b> &rarr; tambahkan barisnya beserta "
			"<b>Conversion Factor</b>. Kalau satuan itu memang sama dengan satuan stok, isi faktornya "
			"dengan 1 supaya tercatat sebagai keputusan.</p>"
		),
		title=_("Konversi Satuan Belum Ada"),
	)
@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def item_uoms(doctype, txt, searchfield, start, page_len, filters):
	"""The units this item can be transacted in: its own conversion table, and its stock unit.

	Small by nature -- the widest item here has 59 rows -- so it is assembled in Python rather than
	paged in SQL, which keeps the stock unit easy to guarantee even on the one item whose table is
	missing it.
	"""
	item_code = (filters or {}).get("item_code")
	if not item_code:
		return []

	item = frappe.get_cached_value("Item", item_code, ["variant_of", "stock_uom"], as_dict=True)
	if not item:
		return []

	factors = {}
	# the item's own table first, then the template's: setdefault then leaves a variant's own row
	# in place where both define the same unit
	for owner in [item_code] + ([item.variant_of] if item.variant_of else []):
		for row in frappe.get_all(
			"UOM Conversion Detail", filters={"parent": owner}, fields=["uom", "conversion_factor"]
		):
			factors.setdefault(row.uom, row.conversion_factor)
	# one item here has no row for its own stock unit, and that unit is always transactable
	factors.setdefault(item.stock_uom, 1)

	needle = (txt or "").lower()
	found = [(uom, flt(factor)) for uom, factor in factors.items() if needle in (uom or "").lower()]
	# the stock unit first, then by what they are worth: the small packs before the sacks
	found.sort(key=lambda pair: (pair[0] != item.stock_uom, pair[1], pair[0]))

	# plain %g, not fmt_money: this is a ratio, and the site's money format writes 40 as "40,00"
	return [
		[uom, _("1 {0} = {1} {2}").format(uom, ("%g" % flt(factor)), item.stock_uom)]
		# (cint, not flt: a slice index must be a whole number)
		for uom, factor in found[cint(start) : cint(start) + (cint(page_len) or 20)]
	]
