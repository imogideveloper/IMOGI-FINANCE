# Copyright (c) 2026, Imogi and contributors
"""Why a menu item ran out, not just that it did.

`pos_variant.producible_qty()` already answers "how many can I make": it walks the BOM, and for each
component takes the smaller of what that component can supply. The number it returns IS the smallest
of those ratios -- but it throws away which component produced it, which is the only part anyone can
act on. An outlet seeing "Stok: 3" on a paket cannot tell whether to buy chicken or palm sugar.

So this walks the same tree the same way and carries the reason down with the number. It deliberately
mirrors `producible_qty` rather than reading `BOM Explosion Item`: the explosion flattens a
sub-assembly into raw materials, while `producible_qty` treats a sub-assembly as "how many of IT can
be made". The two can disagree slightly, and a reason that disagrees with the badge beside it is
worse than no reason at all.
"""

from __future__ import annotations

import frappe
from frappe.utils import flt

# A raw material is an item with no BOM of its own: its Bin balance is the real bound.
# Everything else is made, and bounded by what it is made from.


def _limit(item_code: str, warehouse: str, cache: dict, seen: frozenset) -> tuple[float, dict | None]:
	"""(how many of `item_code` can be made, the raw material that caps it).

	The blocker's `need` is per one unit of `item_code`, built up as the recursion unwinds: a paket
	needing 0.5 sambal, and sambal needing 10 g palm sugar, needs 5 g of palm sugar per paket.
	"""
	if item_code in cache:
		return cache[item_code]
	if item_code in seen:
		# a circular BOM should not exist; looping forever would be far worse than reporting none
		return 0.0, None
	seen = seen | {item_code}

	bom_name = frappe.db.get_value("Item", item_code, "default_bom")
	if not bom_name:
		stock = flt(
			frappe.db.get_value("Bin", {"item_code": item_code, "warehouse": warehouse}, "actual_qty")
			or 0
		)
		result = (stock, {"item_code": item_code, "stock": stock, "need": 1.0})
		cache[item_code] = result
		return result

	bom_qty = flt(frappe.db.get_value("BOM", bom_name, "quantity")) or 1
	components = frappe.get_all("BOM Item", filters={"parent": bom_name}, fields=["item_code", "qty"])

	best: tuple[float, dict | None] | None = None
	for row in components:
		per_unit = flt(row.qty) / bom_qty
		if per_unit <= 0:
			continue
		available, blocker = _limit(row.item_code, warehouse, cache, seen)
		ratio = available / per_unit
		if best is None or ratio < best[0]:
			scaled = None
			if blocker:
				# never mutate the cached dict: the same raw material caps several products
				scaled = dict(blocker)
				scaled["need"] = blocker["need"] * per_unit
			best = (ratio, scaled)

	result = best if best is not None else (0.0, None)
	cache[item_code] = result
	return result


def _decorate(blocker: dict | None) -> dict | None:
	if not blocker:
		return None
	name, uom = frappe.db.get_value("Item", blocker["item_code"], ["item_name", "stock_uom"]) or (None, None)
	return {
		"item_code": blocker["item_code"],
		"item_name": name,
		"uom": uom,
		"stock": blocker["stock"],
		"need": blocker["need"],
	}


def _variants_of(item_code: str) -> list[str]:
	if not frappe.db.get_value("Item", item_code, "has_variants"):
		return []
	return frappe.get_all(
		"Item", filters={"variant_of": item_code, "disabled": 0, "is_sales_item": 1}, pluck="name"
	)


def for_item(item_code: str, warehouse: str, cache: dict | None = None) -> dict:
	"""What caps this item, and how many it can make.

	A template has no recipe: its card shows the best of its variants (see `_rollup_templates`), so
	the reason shown must be that variant's reason, not an average of them.
	"""
	cache = {} if cache is None else cache
	variants = _variants_of(item_code)
	if variants:
		best_code, best_qty, best_blocker = None, -1.0, None
		for variant in variants:
			qty, blocker = _limit(variant, warehouse, cache, frozenset())
			if qty > best_qty:
				best_code, best_qty, best_blocker = variant, qty, blocker
		return {
			"item_code": item_code,
			"via_variant": best_code,
			"servings": best_qty if best_qty > 0 else 0.0,
			"blocker": _decorate(best_blocker),
		}

	qty, blocker = _limit(item_code, warehouse, cache, frozenset())
	return {
		"item_code": item_code,
		"via_variant": None,
		"servings": qty,
		"blocker": _decorate(blocker),
	}


@frappe.whitelist()
def limiting_ingredient(item_code: str, pos_profile: str | None = None, warehouse: str | None = None) -> dict:
	"""For the POS card: the one ingredient to blame, as plain numbers the till can render."""
	warehouse = warehouse or (
		pos_profile and frappe.db.get_value("POS Profile", pos_profile, "warehouse")
	)
	if not warehouse:
		return {}
	return for_item(item_code, warehouse)


def _leaf_needs(item_code: str, warehouse: str, cache: dict, seen: frozenset) -> dict[str, float]:
	"""{raw material: how much of it one unit of `item_code` needs}.

	Where a raw material is reached by more than one path, the **largest** need wins rather than the
	sum. That matches how `producible_qty` counts: it takes the minimum ratio branch by branch and
	never pools a shared ingredient, so the tightest path is the one that decides the number. Summing
	would produce a figure the badge never agrees with.
	"""
	key = ("leaves", item_code)
	if key in cache:
		return cache[key]
	if item_code in seen:
		return {}
	seen = seen | {item_code}

	bom_name = frappe.db.get_value("Item", item_code, "default_bom")
	if not bom_name:
		result = {item_code: 1.0}
		cache[key] = result
		return result

	bom_qty = flt(frappe.db.get_value("BOM", bom_name, "quantity")) or 1
	needs: dict[str, float] = {}
	for row in frappe.get_all("BOM Item", filters={"parent": bom_name}, fields=["item_code", "qty"]):
		per_unit = flt(row.qty) / bom_qty
		if per_unit <= 0:
			continue
		for leaf, leaf_need in _leaf_needs(row.item_code, warehouse, cache, seen).items():
			scaled = leaf_need * per_unit
			if scaled > needs.get(leaf, 0):
				needs[leaf] = scaled

	cache[key] = needs
	return needs


def ingredients_of(item_code: str, warehouse: str, cache: dict | None = None,
                   limit: int | None = None) -> list[dict]:
	"""Every raw material behind one menu item, tightest first.

	"Tightest" = how many servings of this menu its stock supports. The first row therefore carries
	the same number the menu itself shows, which is the point: the list explains the badge instead of
	sitting beside it.
	"""
	cache = {} if cache is None else cache
	rows = []
	for leaf, need in _leaf_needs(item_code, warehouse, cache, frozenset()).items():
		if need <= 0:
			continue
		stock = flt(
			frappe.db.get_value("Bin", {"item_code": leaf, "warehouse": warehouse}, "actual_qty") or 0
		)
		name, uom = frappe.db.get_value("Item", leaf, ["item_name", "stock_uom"]) or (None, None)
		rows.append({
			"item": leaf,
			"item_name": name,
			"uom": uom,
			"stock": stock,
			"need": need,
			"servings": stock / need,
		})
	rows.sort(key=lambda r: r["servings"])
	return rows[:limit] if limit else rows


def menu_shortage_rows(pos_profile: str | None = None, warehouse: str | None = None,
                       max_servings: float = 10, per_menu: int = 5) -> list[dict]:
	"""Menus running low, each followed by the ingredients that are running them low.

	Read top-down: a bold row is a dish about to become unsellable, and the rows indented under it
	are what to buy, the first one being the reason it is on the list at all.
	"""
	warehouse = warehouse or (
		pos_profile and frappe.db.get_value("POS Profile", pos_profile, "warehouse")
	)
	if not warehouse:
		return []

	cache: dict = {}
	out: list[dict] = []

	menus = []
	for code in menu_cards(pos_profile):
		result = for_item(code, warehouse, cache)
		# no blocker means no recipe and no stock tracking -- a service line, never "short"
		if not result.get("blocker") or (result.get("servings") or 0) > max_servings:
			continue
		menus.append((result["servings"], code, result.get("via_variant")))

	menus.sort()
	for servings, code, via in menus:
		out.append({
			"item": code,
			"item_name": frappe.db.get_value("Item", code, "item_name"),
			"servings": servings,
			"stock": None,
			"need": None,
			"uom": None,
			"indent": 0,
			"parent_item": None,
		})
		for position, row in enumerate(ingredients_of(via or code, warehouse, cache, limit=per_menu)):
			# the tightest one is why this menu is on the list; the rest are what runs out next
			out.append({**row, "indent": 1, "parent_item": code, "is_cause": position == 0})

	return out


# --------------------------------------------------------------------------- the shopping list


def menu_cards(pos_profile: str | None = None) -> list[str]:
	"""The items the POS shows as cards: templates stand for their variants, so a variant is not
	counted again on its own. Mirrors what an outlet actually sees on the till."""
	from imogi_finance import pos_variant

	items = frappe.get_all(
		"Item",
		filters={
			"disabled": 0,
			"is_sales_item": 1,
			"variant_of": ["in", ["", None]],
		},
		pluck="name",
	)
	if pos_profile:
		prefixes = pos_variant.profile_prefixes(pos_profile)
		if prefixes:
			extra = pos_variant.profile_extra_items(pos_profile)
			items = [c for c in items if pos_variant._visible(c, prefixes, extra)]
	return items


def shortage_rows(pos_profile: str | None = None, warehouse: str | None = None,
                  max_servings: float = 10) -> list[dict]:
	"""One row per ingredient that is holding menu items back, worst first.

	Ranked by how many menu items it blocks, because that is what makes a purchase worth making: an
	ingredient capping eleven dishes is a different errand from one capping a single side order.
	"""
	warehouse = warehouse or (
		pos_profile and frappe.db.get_value("POS Profile", pos_profile, "warehouse")
	)
	if not warehouse:
		return []

	cache: dict = {}
	by_ingredient: dict[str, dict] = {}

	for code in menu_cards(pos_profile):
		result = for_item(code, warehouse, cache)
		blocker = result.get("blocker")
		servings = result.get("servings") or 0
		# an item with no recipe and no stock tracking is not "short", it is just not tracked
		if not blocker or servings > max_servings:
			continue

		row = by_ingredient.setdefault(blocker["item_code"], {
			"ingredient": blocker["item_code"],
			"ingredient_name": blocker["item_name"],
			"uom": blocker["uom"],
			"stock": blocker["stock"],
			"blocked": 0,
			"min_servings": None,
			"worst_item": None,
			"worst_item_name": None,
		})
		row["blocked"] += 1
		if row["min_servings"] is None or servings < row["min_servings"]:
			row["min_servings"] = servings
			row["worst_item"] = code
			row["worst_item_name"] = frappe.db.get_value("Item", code, "item_name")

	rows = list(by_ingredient.values())
	rows.sort(key=lambda r: (-r["blocked"], r["min_servings"]))
	return rows
