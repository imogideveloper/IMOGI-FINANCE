# Copyright (c) 2026, Imogi and contributors
"""Ingredient deduction for a sale of a BOM-based product (a "paket" or drink that
has `products_maintain_stock` off - see product_import.py - so it carries no Bin
of its own and ERPNext's normal update_stock path has nothing to move for it).

A Sales Invoice line for such an item is exploded down to its real raw materials
(recursively through any sub-assembly - a component with its own `default_bom`,
e.g. LALAPAN, itself produced rather than separately stocked), the sold qty
scaled through every level, and one Stock Entry (Material Issue) per invoice
consumes the flattened total. That Stock Entry's own GL impact is what actually
posts COGS: Company.default_inventory_account is credited, Company.
default_expense_account debited - both already configured (F & B INVENTORY /
COST OF GOODS SOLD F & B), nothing bespoke needed here for the accounting side.

A plain stock item (is_stock_item=1, no default_bom) is untouched - its own
Sales Invoice Item.warehouse / update_stock already moves it the normal way.

Not handled yet: a return (is_return) does not give ingredients back, and a
historical sale made before this hook existed was never deducted either - both
are left alone rather than guessed at.

A **consolidated** POS invoice is skipped: those lines were already issued at the
till by pos_backflush.py when the sale happened. This module now covers only the
Sales Invoices raised outside the POS.
"""

import frappe
from frappe.utils import flt


def explode_requirements(item_code: str, qty: float, out: dict, _seen: set | None = None) -> None:
	"""Flatten `item_code`'s BOM, recursively through sub-assemblies, into the raw
	materials needed to make `qty` units - accumulated into `out` (item_code -> qty).
	A component with no `default_bom` of its own is a raw material: its line is
	where the recursion bottoms out. `_seen` guards a circular BOM the same way
	pos_variant.producible_qty() does - treated as a dead end, not an infinite loop.
	"""
	_seen = set() if _seen is None else _seen
	if item_code in _seen:
		return
	_seen = {*_seen, item_code}

	bom_name = frappe.db.get_value("Item", item_code, "default_bom")
	if not bom_name:
		out[item_code] = out.get(item_code, 0) + qty
		return

	bom_qty = flt(frappe.db.get_value("BOM", bom_name, "quantity")) or 1
	components = frappe.get_all("BOM Item", filters={"parent": bom_name}, fields=["item_code", "qty"])
	for row in components:
		per_unit = flt(row.qty) / bom_qty
		if per_unit > 0:
			explode_requirements(row.item_code, qty * per_unit, out, _seen)


def deduct_bom_stock(doc, method=None):
	"""Sales Invoice on_submit: one Material Issue Stock Entry per invoice,
	covering every BOM-based line's raw materials at once."""
	if doc.get("is_return") or doc.get("custom_bom_stock_entry"):
		return
	if doc.get("is_consolidated"):
		# A consolidated POS invoice. Its POS Invoices already issued their ingredients at the till
		# (pos_backflush.py), the moment the drink was handed over — doing it again at closing takes
		# the same stock out twice and debits cost of goods sold twice with it, which is exactly what
		# a Trial Balance showed: 21,450.64 against a single 10,725.32 sale.
		#
		# The two are not rivals. A sale at the POS cannot wait until the shift closes to move stock:
		# the card's "how many can be made" badge would lie all day and the till would oversell. A
		# Sales Invoice raised outside the POS has no till and no badge, and is still handled here.
		return

	requirements: dict[str, float] = {}
	warehouse_of: dict[str, str] = {}
	cost_center = doc.get("cost_center")
	for row in doc.items:
		if not flt(row.qty):
			continue
		default_bom = frappe.db.get_value("Item", row.item_code, "default_bom")
		if not default_bom:
			continue  # a plain stock item - its own update_stock path already moved it
		before = set(requirements)
		explode_requirements(row.item_code, flt(row.qty), requirements)
		warehouse = row.get("warehouse") or doc.get("set_warehouse")
		for raw_code in set(requirements) - before:
			warehouse_of[raw_code] = warehouse
		cost_center = cost_center or row.get("cost_center")

	requirements = {code: qty for code, qty in requirements.items() if qty > 0}
	if not requirements:
		return

	expense_account = frappe.get_cached_value("Company", doc.company, "default_expense_account")

	se = frappe.new_doc("Stock Entry")
	se.stock_entry_type = "Material Issue"
	se.company = doc.company
	se.posting_date = doc.posting_date
	se.posting_time = doc.get("posting_time")
	for item_code, qty in requirements.items():
		se.append(
			"items",
			{
				"item_code": item_code,
				"qty": qty,
				"s_warehouse": warehouse_of.get(item_code) or doc.get("set_warehouse"),
				"cost_center": cost_center,
				"expense_account": expense_account,
			},
		)
	se.insert(ignore_permissions=True)
	se.submit()

	frappe.db.set_value(doc.doctype, doc.name, "custom_bom_stock_entry", se.name, update_modified=False)
	doc.custom_bom_stock_entry = se.name


def reverse_bom_stock(doc, method=None):
	"""Sales Invoice on_cancel: cancel the Stock Entry this invoice made, if any -
	giving the raw materials back the same way cancelling any Stock Entry does."""
	se_name = doc.get("custom_bom_stock_entry")
	if not se_name or not frappe.db.exists("Stock Entry", se_name):
		return
	se = frappe.get_doc("Stock Entry", se_name)
	if se.docstatus == 1:
		se.cancel()
