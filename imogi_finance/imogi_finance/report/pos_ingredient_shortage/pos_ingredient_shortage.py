# Copyright (c) 2026, Imogi and contributors
"""Menus about to run out, each opening onto the ingredients running them out.

Read top-down. A top-level row is a dish whose remaining servings have fallen under the filter;
expanding it lists the raw materials behind it, tightest first, so the first child is the reason the
dish is on the list and the ones after it are what runs out next.

The arithmetic lives in `pos_shortage`, which mirrors `pos_variant.producible_qty()` exactly, so the
first child's "Sisa Porsi" always equals its parent's -- the breakdown explains the badge on the till
rather than offering a second opinion about it.
"""

import frappe
from frappe import _

from imogi_finance import pos_shortage


def execute(filters=None):
	filters = frappe._dict(filters or {})
	rows = pos_shortage.menu_shortage_rows(
		pos_profile=filters.get("pos_profile"),
		warehouse=filters.get("warehouse"),
		max_servings=filters.get("max_servings") or 10,
		per_menu=filters.get("per_menu") or 5,
	)
	return columns(), rows


def columns():
	return [
		{
			"fieldname": "item",
			"label": _("Menu / Bahan"),
			"fieldtype": "Link",
			"options": "Item",
			"width": 220,
		},
		{"fieldname": "item_name", "label": _("Nama"), "fieldtype": "Data", "width": 280},
		{
			"fieldname": "servings",
			"label": _("Sisa Porsi"),
			"fieldtype": "Float",
			"precision": 1,
			"width": 110,
		},
		{"fieldname": "stock", "label": _("Sisa Stok"), "fieldtype": "Float", "width": 120},
		{"fieldname": "uom", "label": _("Satuan"), "fieldtype": "Data", "width": 90},
		{
			"fieldname": "need",
			"label": _("Butuh / Porsi"),
			"fieldtype": "Float",
			"precision": 3,
			"width": 120,
		},
	]
