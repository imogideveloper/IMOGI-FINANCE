# Copyright (c) 2026, Imogi and contributors
"""A Product Bundle that runs for a season.

ERPNext's Product Bundle is either on or off (`disabled`), which is the wrong shape for a promo:
a promo starts on a date and ends on one, and somebody has to remember to flip the switch twice.
Two dates say it once.

Both are optional, and an empty one is an open end -- so a bundle with neither set behaves exactly
as it always has. That matters: every bundle that existed before this field has neither.

What reads them is deliberately narrow. `dormant()` keeps a promo off the POS grid outside its
dates, and `check_sale()` refuses an invoice line that is a promo outside them. The stock backflush
(pos_backflush.py) does NOT consult them, and must not: it asks "is this line a bundle" only to know
that its packed_items stand in for it, and a sale submitted or cancelled after the promo closed has
to move the same stock it moved on the way in.
"""

import frappe
from frappe import _
from frappe.utils import format_date, getdate, today


def validate(doc, method=None):
	"""The two dates have to make a period."""
	if not (doc.get("imogi_valid_from") and doc.get("imogi_valid_upto")):
		return
	if getdate(doc.imogi_valid_upto) < getdate(doc.imogi_valid_from):
		frappe.throw(
			_("Berlaku Sampai ({0}) tidak boleh lebih awal dari Berlaku Dari ({1}).").format(
				format_date(doc.imogi_valid_upto), format_date(doc.imogi_valid_from)
			),
			title=_("Periode Promo Terbalik"),
		)


def periods(item_codes) -> dict:
	"""{item_code: (valid_from, valid_upto)} for each of these items that has a bundle switched on.

	One query for the whole page of items: asking per item turned the POS grid into a few hundred
	round trips on an outlet whose menu is mostly paket.
	"""
	codes = [code for code in set(item_codes or []) if code]
	if not codes:
		return {}
	rows = frappe.get_all(
		"Product Bundle",
		filters={"new_item_code": ["in", codes], "disabled": 0},
		fields=["new_item_code", "imogi_valid_from", "imogi_valid_upto"],
	)
	return {row.new_item_code: (row.imogi_valid_from, row.imogi_valid_upto) for row in rows}


def runs_on(period, on_date) -> bool:
	"""Is a promo with this period running on that date? An empty end is an open one."""
	valid_from, valid_upto = period
	on_date = getdate(on_date)
	if valid_from and on_date < getdate(valid_from):
		return False
	if valid_upto and on_date > getdate(valid_upto):
		return False
	return True


def dormant(item_codes, on_date=None) -> set:
	"""Of these items, the ones whose promo is not running on that date.

	An item with no bundle at all is never dormant -- it is not a promo, and nothing here has an
	opinion about it.
	"""
	on_date = on_date or today()
	return {
		item_code
		for item_code, period in periods(item_codes).items()
		if not runs_on(period, on_date)
	}


def check_sale(doc, method=None):
	"""Nothing on this invoice may be a promo sold outside its own dates.

	Read against the invoice's posting_date, not today: a sale made while the promo ran has to keep
	saving, consolidating and being amended afterwards. Today's date would start refusing last
	week's invoices the morning a promo closes.
	"""
	lines = doc.get("items") or []
	on_date = doc.get("posting_date") or today()
	asleep = dormant([line.item_code for line in lines], on_date)
	if not asleep:
		return

	window = periods(list(asleep))
	for line in lines:
		if line.item_code not in asleep:
			continue
		valid_from, valid_upto = window.get(line.item_code, (None, None))
		if valid_from and getdate(on_date) < getdate(valid_from):
			when = _("baru berlaku mulai {0}").format(format_date(valid_from))
		else:
			when = _("sudah berakhir pada {0}").format(format_date(valid_upto))
		frappe.throw(
			_("Baris {0}: promo {1} {2}, jadi tidak bisa dijual dengan tanggal {3}.").format(
				line.idx, frappe.bold(line.item_name or line.item_code), when, format_date(on_date)
			),
			title=_("Promo Di Luar Periode"),
		)
