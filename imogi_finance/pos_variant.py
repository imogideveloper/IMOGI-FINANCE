# Copyright (c) 2026, Imogi and contributors
"""POS variant picker — one card per variant template, size picked in a dialog.

ERPNext's POS drops templates from the grid (`item.has_variants == 0` in
erpnext/selling/page/point_of_sale/point_of_sale.py::get_items) and lists every
variant as its own card. This module flips that: variants are hidden, the template
gets one card priced from its cheapest variant, and pos_variant.js opens a dialog
that resolves the chosen attributes back to a real variant item.

get_items() mirrors erpnext 16.36's version — only the WHERE clause and the
template roll-up differ. Re-check it against upstream on an ERPNext upgrade.
"""

from __future__ import annotations

import math

import frappe
from frappe import _
from frappe.query_builder import Criterion, DocType, Order
from frappe.utils import cint, flt
from frappe.utils.nestedset import get_root_of

from imogi_finance import product_bundle

from erpnext.selling.page.point_of_sale.point_of_sale import (
	check_pos_profile_access,
	filter_result_items,
	get_conditions,
	get_item_group_condition,
	search_by_term,
)
from erpnext.stock.get_item_details import get_conversion_factor


def profile_prefixes(pos_profile) -> list[str]:
	"""The item-code prefixes this outlet is allowed to sell, from its POS Profile.

	An empty setting means "everything" — an outlet is only ever narrowed deliberately.
	"""
	raw = frappe.db.get_value("POS Profile", pos_profile, "imogi_item_prefixes") or ""
	return [part.strip().upper() for part in raw.replace("\n", ",").split(",") if part.strip()]


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def promo_items(doctype, txt, searchfield, start, page_len, filters):
	"""The paket/promo items an outlet can be given by name (POS Profile > Produk Khusus Outlet Ini).

	An item with a Product Bundle behind it: that is the only mark the system carries for "this is a
	package", and it keeps the picker to a handful instead of every sellable item. A disabled bundle
	is left out, as is a disabled or non-sellable item.
	"""
	like = f"%{txt or ''}%"
	return frappe.db.sql(
		"""
		select i.name, i.item_name
		from `tabItem` i
		join `tabProduct Bundle` pb on pb.new_item_code = i.name and pb.disabled = 0
		where i.disabled = 0 and i.is_sales_item = 1 and i.has_variants = 0
		  and (i.name like %(like)s or i.item_name like %(like)s)
		order by i.item_name
		limit %(start)s, %(page_len)s
		""",
		{"like": like, "start": cint(start), "page_len": cint(page_len)},
	)


def profile_extra_items(pos_profile) -> set:
	"""Items this outlet sells by name, on top of whatever its prefixes cover.

	A prefix admits a whole family of codes at once, which is right for a menu and wrong for a promo:
	the promo belongs to one branch. Naming it here keeps that decision on the outlet's own form,
	beside its warehouse and its payment modes, instead of on the item.
	"""
	return set(
		frappe.get_all(
			"IMOGI POS Extra Item",
			filters={"parenttype": "POS Profile", "parent": pos_profile},
			pluck="item",
		)
	)


def _visible(item_code: str, prefixes: list[str], extra: set) -> bool:
	"""Does this outlet sell this item? Named outright, or covered by a prefix.

	An outlet with no prefix list sells everything, as it always has; the named items are only ever
	added to what the prefixes already allow, never a narrowing of it.
	"""
	if item_code in extra:
		return True
	return _code_matches(item_code, prefixes) if prefixes else True


def _code_matches(item_code: str, prefixes: list[str]) -> bool:
	"""Is this item one the outlet's list admits?

	An entry is read two ways. As a prefix: "DS" admits DS-004, and the separator is part of the
	comparison so DS never swallows DSC. As a whole item code: "BUY1G1" admits exactly that item and
	nothing else -- which is how a promo keeps a name a person can read instead of being bent into
	the drinks numbering, and how one branch can be given a promo the others do not get.
	"""
	code = (item_code or "").upper()
	return any(code == prefix or code.startswith(f"{prefix}-") for prefix in prefixes)


@frappe.whitelist()
def get_items(start, page_length, price_list, item_group, pos_profile, search_term=""):
	check_pos_profile_access(pos_profile)

	warehouse, hide_unavailable_items = frappe.db.get_value(
		"POS Profile", pos_profile, ["warehouse", "hide_unavailable_items"]
	)
	prefixes = profile_prefixes(pos_profile)

	result = []

	if search_term:
		result = search_by_term(search_term, warehouse, price_list) or []
		filter_result_items(result, pos_profile)
		if result and isinstance(result, dict):
			# the barcode/serial path bypasses the query below, so narrow it here too -- including for an
			# outlet with no prefix list at all, which still must not see another branch's pinned promo
			extra = profile_extra_items(pos_profile)
			if prefixes:
				result["items"] = [
					row
					for row in result.get("items", [])
					if _visible(row.get("item_code"), prefixes, extra)
				]
		if result:
			return result

	if not frappe.db.exists("Item Group", item_group):
		item_group = get_root_of("Item Group")

	lft, rgt = frappe.db.get_value("Item Group", item_group, ["lft", "rgt"])

	item = frappe.qb.DocType("Item")
	item_group_dt = frappe.qb.DocType("Item Group")

	item_group_subquery = (
		frappe.qb.from_(item_group_dt)
		.select(item_group_dt.name)
		.where((item_group_dt.lft >= lft) & (item_group_dt.rgt <= rgt))
	)

	query = (
		frappe.qb.from_(item)
		.select(
			item.name.as_("item_code"),
			item.item_name,
			item.description,
			item.stock_uom,
			item.image.as_("item_image"),
			item.is_stock_item,
			item.sales_uom,
			item.has_variants,
		)
		.where(
			(item.disabled == 0)
			# upstream reads `has_variants == 0`, which hides templates and shows every
			# variant. Hiding variants instead leaves plain items + one template card.
			& ((item.variant_of.isnull()) | (item.variant_of == ""))
			& (item.is_sales_item == 1)
			& (item.is_fixed_asset == 0)
			& (item.item_group.isin(item_group_subquery))
			& get_conditions(search_term, item)
		)
	)

	item_group_condition = get_item_group_condition(pos_profile, item)
	if item_group_condition is not None:
		query = query.where(item_group_condition)

	# the same two readings as _code_matches: a prefix with its separator, or a whole item code
	by_prefix = (
		Criterion.any(
			[item.name.like(f"{prefix}-%") for prefix in prefixes]
			+ [item.name == prefix for prefix in prefixes]
		)
		if prefixes
		else None
	)
	# plus whatever this outlet names item by item (a promo, which no prefix should drag in).
	# Only ever widens the prefix rule: an outlet with no prefixes already sells everything.
	extra = profile_extra_items(pos_profile)
	if by_prefix is not None:
		if extra:
			by_prefix = by_prefix | item.name.isin(list(extra))
		query = query.where(by_prefix)

	if hide_unavailable_items:
		bin_dt = frappe.qb.DocType("Bin")
		query = (
			query.left_join(bin_dt)
			.on(bin_dt.item_code == item.name)
			.where(
				# a template owns no Bin row of its own — its stock lives on the variants,
				# so exempt it here and let _rollup_templates() sum the children.
				(item.has_variants == 1)
				| (item.is_stock_item == 0)
				| ((item.is_stock_item == 1) & (bin_dt.warehouse == warehouse) & (bin_dt.actual_qty > 0))
			)
		)

	items_data = (
		query.orderby(item.name, order=Order.asc).limit(cint(page_length)).offset(cint(start)).run(as_dict=1)
	)

	if not items_data:
		return result

	# a promo that has not started, or is over, is not on today's menu. Only an item with a Product
	# Bundle behind it can be dormant; everything else passes straight through.
	asleep = product_bundle.dormant([row.item_code for row in items_data])
	if asleep:
		items_data = [row for row in items_data if row.item_code not in asleep]
		if not items_data:
			return result

	current_date = frappe.utils.today()
	qty_cache: dict[str, float] = {}

	for item in items_data:
		# whole servings only: the ingredients for 1.67 drinks make one drink, and a card reading
		# "1.67" invites the cashier to sell a second one that cannot be made
		item.actual_qty = math.floor(producible_qty(item.item_code, warehouse, qty_cache))
		# Whether actual_qty means anything for this item. A stocked item and a BOM-based one both
		# run out; a service line (a delivery fee, say) reads zero forever and must never be taken
		# for sold out, or the till would refuse to charge for it.
		item.imf_tracked = (
			1
			if item.is_stock_item
			or frappe.db.get_value("Item", item.item_code, "default_bom")
			# a promo runs out too, through the components of its bundle
			or frappe.db.exists("Product Bundle", {"new_item_code": item.item_code, "disabled": 0})
			else 0
		)

		ItemPrice = DocType("Item Price")
		item_prices = (
			frappe.qb.from_(ItemPrice)
			.select(
				ItemPrice.price_list_rate,
				ItemPrice.currency,
				ItemPrice.uom,
				ItemPrice.batch_no,
				ItemPrice.valid_from,
				ItemPrice.valid_upto,
			)
			.where(ItemPrice.price_list == price_list)
			.where(ItemPrice.item_code == item.item_code)
			.where(ItemPrice.selling == 1)
			.where((ItemPrice.valid_from <= current_date) | (ItemPrice.valid_from.isnull()))
			.where((ItemPrice.valid_upto >= current_date) | (ItemPrice.valid_upto.isnull()))
			.orderby(ItemPrice.valid_from, order=Order.desc)
		).run(as_dict=True)

		stock_uom_price = next((d for d in item_prices if d.get("uom") == item.stock_uom), {})
		item_uom = item.stock_uom
		item_uom_price = stock_uom_price

		if item.sales_uom and item.sales_uom != item.stock_uom:
			item_uom = item.sales_uom
			sales_uom_price = next((d for d in item_prices if d.get("uom") == item.sales_uom), {})
			if sales_uom_price:
				item_uom_price = sales_uom_price

		if item_prices and not item_uom_price:
			item_uom = item_prices[0].get("uom")
			item_uom_price = item_prices[0]

		item_conversion_factor = get_conversion_factor(item.item_code, item_uom).get("conversion_factor")

		if item.stock_uom != item_uom:
			item.actual_qty = item.actual_qty // item_conversion_factor

		if item_uom_price and item_uom != item_uom_price.get("uom"):
			item_uom_price.price_list_rate = item_uom_price.price_list_rate * item_conversion_factor

		result.append(
			{
				**item,
				"price_list_rate": item_uom_price.get("price_list_rate"),
				"currency": item_uom_price.get("currency"),
				"uom": item_uom,
				"batch_no": item_uom_price.get("batch_no"),
			}
		)

	_rollup_templates(result, warehouse, price_list, qty_cache)

	return {"items": result}


def _rollup_templates(rows, warehouse, price_list, qty_cache=None):
	"""Price and stock a template card from the variants underneath it.

	A template carries no Item Price and no Bin row, so without this every template
	renders as "Rp 0" with zero stock.
	"""
	templates = [row for row in rows if cint(row.get("has_variants"))]
	if not templates:
		return

	variant_rows = frappe.get_all(
		"Item",
		filters={
			"variant_of": ["in", [row["item_code"] for row in templates]],
			"disabled": 0,
			"is_sales_item": 1,
		},
		fields=["name", "variant_of"],
	)
	if not variant_rows:
		return

	children: dict[str, list[str]] = {}
	for row in variant_rows:
		children.setdefault(row.variant_of, []).append(row.name)

	all_variants = [name for names in children.values() for name in names]
	price_map, currency = _variant_price_map(all_variants, price_list)
	qty_map = _variant_qty_map(all_variants, warehouse, qty_cache)

	for row in templates:
		names = children.get(row["item_code"], [])
		rates = [price_map[name] for name in names if name in price_map]
		row["price_list_rate"] = min(rates) if rates else 0
		# the JS reads these to label the card and to open the picker on click
		row["imf_price_from"] = 1 if len(set(rates)) > 1 else 0
		# The best single size, not the sizes added together. Summing them double-counts every
		# ingredient the sizes share: Nasi Putih and Nasi Uduk each reached 0.8 of a serving off the
		# same four jeruk limo, and 0.8 + 0.8 floored to 1, so a card the kitchen could not fill
		# stayed lit. They compete for one stock, so what the template can actually produce is
		# whichever size goes furthest -- and that is zero exactly when every size is zero, which is
		# the rule this card is meant to follow.
		#
		# whole servings, as for a plain card: this overwrites the floor applied in get_items, so
		# without it a template reads "75.72727272727272" on its badge
		row["actual_qty"] = math.floor(max((qty_map.get(name, 0) for name in names), default=0))
		# a template is sold out when every size under it is; its variants carry the recipes
		row["imf_tracked"] = 1 if names else 0
		if currency and not row.get("currency"):
			row["currency"] = currency


def _variant_price_map(item_codes, price_list):
	"""Cheapest valid selling rate per item, plus the currency they're quoted in."""
	if not item_codes:
		return {}, None

	today = frappe.utils.today()
	ItemPrice = DocType("Item Price")
	rows = (
		frappe.qb.from_(ItemPrice)
		.select(ItemPrice.item_code, ItemPrice.price_list_rate, ItemPrice.currency)
		.where(ItemPrice.price_list == price_list)
		.where(ItemPrice.selling == 1)
		.where(ItemPrice.item_code.isin(item_codes))
		.where((ItemPrice.valid_from <= today) | (ItemPrice.valid_from.isnull()))
		.where((ItemPrice.valid_upto >= today) | (ItemPrice.valid_upto.isnull()))
	).run(as_dict=True)

	price_map: dict[str, float] = {}
	currency = None
	for row in rows:
		if row.price_list_rate is None:
			continue
		rate = flt(row.price_list_rate)
		if row.item_code not in price_map or rate < price_map[row.item_code]:
			price_map[row.item_code] = rate
		currency = currency or row.currency

	return price_map, currency


def _variant_qty_map(item_codes, warehouse, cache=None):
	if not item_codes or not warehouse:
		return {}
	cache = {} if cache is None else cache
	return {code: producible_qty(code, warehouse, cache) for code in item_codes}


def producible_qty(item_code: str, warehouse: str, _cache: dict | None = None, _seen: set | None = None) -> float:
	"""How many units of `item_code` can be made right now, from its BOM and the
	real stock of its components - not its own Bin balance, which is always 0:
	`products_maintain_stock` defaults off for these (see product_import.py), so
	nothing is ever actually received into or deducted from their own stock.

	Recurses through sub-assemblies (a component with its own `default_bom`, e.g.
	LALAPAN - sold on its own and also an ingredient of every paket, see
	product_import.py's sub-assembly rule): its availability is what *it* can be
	made into, not a Bin row it never has either. A component with no BOM of its
	own is a genuine raw material, bounded by its real Bin balance.

	`_cache` is shared across one `_variant_qty_map()` call so a sub-assembly used
	by several products in the same page (LALAPAN again) is only walked once.
	`_seen` guards a circular BOM - no such thing should exist, but looping
	forever over one would be a much worse failure than just reporting 0.
	"""
	_cache = {} if _cache is None else _cache
	if item_code in _cache:
		return _cache[item_code]
	_seen = set() if _seen is None else _seen
	if item_code in _seen:
		return 0
	_seen = {*_seen, item_code}

	bom_name = frappe.db.get_value("Item", item_code, "default_bom")
	if not bom_name:
		# A Product Bundle holds no recipe of its own: it can be made as often as its scarcest
		# component allows, and each component is asked the same question, so one that is itself a
		# recipe is measured by its raw materials rather than by a Bin row it never has.
		bundle = frappe.db.get_value(
			"Product Bundle", {"new_item_code": item_code, "disabled": 0}, "name"
		)
		if bundle:
			limits = []
			for row in frappe.get_all(
				"Product Bundle Item", filters={"parent": bundle}, fields=["item_code", "qty"]
			):
				per_unit = flt(row.qty)
				if per_unit <= 0:
					continue
				limits.append(producible_qty(row.item_code, warehouse, _cache, _seen) / per_unit)
			result = min(limits) if limits else 0
			_cache[item_code] = result
			return result
		qty = flt(frappe.db.get_value("Bin", {"item_code": item_code, "warehouse": warehouse}, "actual_qty") or 0)
		_cache[item_code] = qty
		return qty

	bom_qty = flt(frappe.db.get_value("BOM", bom_name, "quantity")) or 1
	components = frappe.get_all("BOM Item", filters={"parent": bom_name}, fields=["item_code", "qty"])

	limits = []
	for row in components:
		per_unit = flt(row.qty) / bom_qty
		if per_unit <= 0:
			continue
		available = producible_qty(row.item_code, warehouse, _cache, _seen)
		limits.append(available / per_unit)

	result = min(limits) if limits else 0
	_cache[item_code] = result
	return result


@frappe.whitelist()
def get_item_code_prefixes():
	"""Every item-code prefix in use, with how many sellable items carry it.

	Feeds the badge picker on the POS Profile form, so the list maintains itself as
	new product lines are imported.
	"""
	frappe.has_permission("Item", throw=True)

	# not aliased `items`: frappe._dict resolves .items to dict.items, not the column
	rows = frappe.db.sql(
		"""
		select substring_index(name, '-', 1) as prefix, count(*) as item_count
		from tabItem
		where disabled = 0 and is_sales_item = 1 and ifnull(variant_of, '') = ''
			and name like '%-%'
		group by prefix
		order by prefix
		""",
		as_dict=True,
	)
	return [
		{"prefix": row["prefix"].upper(), "items": row["item_count"]} for row in rows if row["prefix"]
	]


@frappe.whitelist()
def get_variant_options(template, price_list, pos_profile):
	"""Attribute values that have a real, sellable variant behind them.

	Returns the whole variant matrix so the dialog can resolve a pick client-side
	instead of round-tripping on every selection change.
	"""
	check_pos_profile_access(pos_profile)

	item_row = frappe.db.get_value("Item", template, ["has_variants", "item_name", "image"], as_dict=True)
	if not item_row:
		frappe.throw(_("Item {0} not found").format(template))
	if not cint(item_row.has_variants):
		frappe.throw(_("Item {0} is not a variant template").format(template))

	warehouse = frappe.db.get_value("POS Profile", pos_profile, "warehouse")

	variants = frappe.get_all(
		"Item",
		filters={"variant_of": template, "disabled": 0, "is_sales_item": 1},
		fields=["name as item_code", "item_name", "stock_uom", "sales_uom", "image"],
		order_by="name asc",
	)
	if not variants:
		frappe.throw(_("No sellable variant found for {0}").format(template))

	codes = [row.item_code for row in variants]
	price_map, currency = _variant_price_map(codes, price_list)
	qty_map = _variant_qty_map(codes, warehouse)

	attr_rows = frappe.get_all(
		"Item Variant Attribute",
		filters={"parent": ["in", codes], "parenttype": "Item"},
		fields=["parent", "attribute", "attribute_value", "idx"],
		order_by="idx asc",
	)

	attributes_by_item: dict[str, dict[str, str]] = {}
	attribute_order: list[str] = []
	values_seen: dict[str, list[str]] = {}

	for row in attr_rows:
		attributes_by_item.setdefault(row.parent, {})[row.attribute] = row.attribute_value
		if row.attribute not in attribute_order:
			attribute_order.append(row.attribute)
			values_seen[row.attribute] = []
		if row.attribute_value not in values_seen[row.attribute]:
			values_seen[row.attribute].append(row.attribute_value)

	variant_payload = []
	for row in variants:
		variant_payload.append(
			{
				"item_code": row.item_code,
				"item_name": row.item_name,
				"image": row.image or item_row.image,
				"uom": row.sales_uom or row.stock_uom,
				"stock_uom": row.stock_uom,
				"rate": price_map.get(row.item_code, 0),
				"has_rate": 1 if row.item_code in price_map else 0,
				"actual_qty": qty_map.get(row.item_code, 0),
				"attributes": attributes_by_item.get(row.item_code, {}),
			}
		)

	return {
		"item_code": template,
		"item_name": item_row.item_name,
		"image": item_row.image,
		"currency": currency or frappe.db.get_value("Price List", price_list, "currency"),
		"attributes": [{"attribute": name, "values": values_seen[name]} for name in attribute_order],
		"variants": variant_payload,
	}
