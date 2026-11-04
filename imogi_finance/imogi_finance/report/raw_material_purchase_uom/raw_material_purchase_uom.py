# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""Raw Material Purchase UOM: one row per (raw material x purchase-UOM option), so all
121 BBK-xxx items' conversion factors (Item.uoms, see imogi_finance.wire_uom_conversions
- a one-off script, not a stored rule) can be reviewed together instead of opening each
Item's own form. A LEFT JOIN keeps an item with no UOM options in the list (UOM / Factor
blank) rather than dropping it, so the still-unmapped ones (odd stock UOM like POTONG,
UNITS, PACK, SLICE, BUNGKUS, "BOTOL 65 ML") stay visible as gaps to fill in.
"""

import frappe


def execute(filters=None):
	filters = filters or {}
	columns = get_columns()
	data = get_data(filters)
	return columns, data


def get_columns():
	return [
		{"label": "Item Code", "fieldname": "item_code", "fieldtype": "Link", "options": "Item", "width": 110},
		{"label": "Item Name", "fieldname": "item_name", "fieldtype": "Data", "width": 240},
		{"label": "Stock UOM", "fieldname": "stock_uom", "fieldtype": "Link", "options": "UOM", "width": 110},
		{
			"label": "Default Purchase UOM",
			"fieldname": "purchase_uom",
			"fieldtype": "Link",
			"options": "UOM",
			"width": 160,
		},
		{"label": "UOM (Opsi Beli)", "fieldname": "uom", "fieldtype": "Link", "options": "UOM", "width": 180},
		{"label": "Conversion Factor", "fieldname": "conversion_factor", "fieldtype": "Float", "width": 130},
	]


def get_data(filters):
	conditions = ["i.item_code LIKE 'BBK-%%'"]
	values = {}

	if filters.get("item_code"):
		conditions.append("i.item_code = %(item_code)s")
		values["item_code"] = filters["item_code"]

	if filters.get("stock_uom"):
		conditions.append("i.stock_uom = %(stock_uom)s")
		values["stock_uom"] = filters["stock_uom"]

	if filters.get("only_unmapped"):
		conditions.append("ucd.name IS NULL")

	where_clause = " AND ".join(conditions)

	return frappe.db.sql(
		f"""
		SELECT
			i.item_code, i.item_name, i.stock_uom, i.purchase_uom,
			ucd.uom, ucd.conversion_factor
		FROM `tabItem` i
		LEFT JOIN `tabUOM Conversion Detail` ucd
			ON ucd.parent = i.item_code AND ucd.parenttype = 'Item'
		WHERE {where_clause}
		ORDER BY i.item_code, ucd.conversion_factor
		""",
		values,
		as_dict=True,
	)
