# Copyright (c) 2026, Imogi and contributors
"""One-shot importer for the Dirnosaurus product mapping sheet.

The sheet is parent/child: a product row (carrying Produk/Harga Jual) followed by
its component rows (Komponen + Qty/UOM/Harga). A single pass creates, in
dependency order:

    Item Attribute -> raw-material Item -> product Item (template + variants)
                   -> BOM (submitted, children first) -> Item Price (selling)

Submitting the BOM is what makes the recipe stick: ERPNext's BOM.manage_default_bom
writes Item.default_bom itself, so a product never has its BOM attached by hand.

Three rules worth knowing before editing this:

1. **Item codes are used verbatim.** A row coded `PLT-052-STD` becomes the item
   `PLT-052-STD`, suffix and all. Rewriting codes would desync the product row from
   the component rows that reference it.

2. **A code that is both a product row and a component row is a sub-assembly**
   (LALAPAN is sold on its own and is also an ingredient of every paket). It is
   created once, as a sellable product with its own BOM, and referenced by that same
   code inside the parent BOMs — never duplicated into a raw material.

3. **BOMs are built children-first.** ERPNext prices a sub-assembly line from that
   item's own BOM (set_rate_of_sub_assembly_item_based_on_bom), so the child BOM has
   to exist before the parent is submitted or the parent costs off a stale rate.

Raw-material cost reaches the BOM through Item.valuation_rate: BOM.rm_cost_as_per has
no "manual" mode, and get_valuation_rate() falls back to the Item field while an item
has no stock ledger, so the sheet's price lands exactly.

Everything is keyed by item code and safe to re-run. Call with dry_run=1 first.
"""

from __future__ import annotations

import csv
import io

import frappe
from frappe import _
from frappe.utils import cint, flt

# Columns that may carry a variant dimension. The first one populated for a family
# becomes that family's Item Attribute.
DIMENSION_COLUMNS = ("Temperatur", "Ukuran", "Warna", "Jenis Nasi")

DEFAULT_PRODUCT_UOM = "PCS"


# ---------------------------------------------------------------- parsing


def parse_mapping(csv_text: str) -> list[dict]:
	"""Flat parent/child rows -> a list of products, each with its components."""
	reader = csv.DictReader(io.StringIO(csv_text))
	products: list[dict] = []
	current: dict | None = None

	for raw in reader:
		row = {(key or "").strip(): (value or "").strip() for key, value in raw.items() if key}
		code = row.get("Item Code", "")
		if not code:
			continue

		if row.get("Komponen"):
			# a component line belongs to the product line above it
			if current is None:
				continue
			current["components"].append(
				{
					"code": code,
					"name": row["Komponen"],
					"qty": flt(row.get("Qty")),
					"uom": row.get("UOM") or DEFAULT_PRODUCT_UOM,
					"rate": flt(row.get("Harga")),
				}
			)
			continue

		current = {
			"code": code,
			"produk": row.get("Produk", ""),
			"dimensions": {column: row.get(column, "") for column in DIMENSION_COLUMNS},
			"harga_jual": flt(row.get("Harga Jual")),
			"components": [],
		}
		products.append(current)

	return products


def _family_dimension(options: list[dict]) -> str | None:
	for column in DIMENSION_COLUMNS:
		if any(option["dimensions"].get(column) for option in options):
			return column
	return None


def build_plan(products: list[dict]) -> dict:
	"""Group rows into families, and split component codes into sub-assembly vs raw."""
	families: dict[str, list[dict]] = {}
	for product in products:
		base = product["code"].rsplit("-", 1)[0]
		families.setdefault(base, []).append(product)

	plan_families = []
	for base, options in families.items():
		dimension = _family_dimension(options)
		# the code suffix is the attribute abbreviation the sheet already uses
		# (Reguler -> REG, Jumbo -> JMB, Hot -> HOT ...)
		for option in options:
			option["abbr"] = option["code"].rsplit("-", 1)[1]
			option["value"] = option["dimensions"].get(dimension, "") if dimension else ""

		plan_families.append(
			{
				"base": base,
				"produk": options[0]["produk"],
				"dimension": dimension,
				"is_template": bool(dimension),
				"options": options,
			}
		)

	product_codes = {product["code"] for product in products}
	component_codes = {
		component["code"] for product in products for component in product["components"]
	}

	return {
		"families": plan_families,
		"product_codes": product_codes,
		# a code on both sides of the sheet is a sub-assembly, not a raw material
		"subassembly_codes": product_codes & component_codes,
		"raw_material_codes": component_codes - product_codes,
	}


def _component_costs(products: list[dict], raw_codes: set[str]) -> tuple[dict, list[str]]:
	"""One price and UOM per raw-material code, flagging any row that disagrees.

	A sheet that merges several generations quotes the same component more than once
	(GULA PASIR at 17.28 in the older block and 17.7 in the newer one). The **last
	non-zero** row wins: later rows are the refreshed ones, and skipping zeros keeps a
	blank cell from wiping a real price.
	"""
	seen: dict[str, dict] = {}
	warnings: list[str] = []

	for product in products:
		for component in product["components"]:
			code = component["code"]
			if code not in raw_codes:
				continue
			entry = seen.setdefault(
				code, {"name": component["name"], "uom": component["uom"], "rates": []}
			)
			entry["rates"].append(component["rate"])
			if entry["uom"] != component["uom"]:
				warnings.append(
					_("{0}: UOM differs between rows ({1} vs {2}) — using {1}").format(
						code, entry["uom"], component["uom"]
					)
				)

	costs = {}
	for code, entry in seen.items():
		non_zero = [rate for rate in entry["rates"] if rate > 0]
		chosen = non_zero[-1] if non_zero else 0
		distinct = sorted(set(entry["rates"]))
		if len(distinct) > 1:
			warnings.append(
				_("{0} ({1}): price differs between rows {2} — using the last non-zero, {3}").format(
					code, entry["name"], distinct, chosen
				)
			)
		costs[code] = {"name": entry["name"], "uom": entry["uom"], "rate": chosen}

	return costs, warnings


def _subassembly_uoms(products: list[dict], subassembly_codes: set[str]) -> tuple[dict, list[str]]:
	"""The UOM a sub-assembly is consumed in becomes its stock UOM.

	LALAPAN is always drawn in `Porsi` and CREAM CHEESE in `ML`; adopting that as the
	item's stock UOM is what keeps the BOM line from needing a conversion factor that
	nobody has defined.
	"""
	seen: dict[str, set[str]] = {}
	for product in products:
		for component in product["components"]:
			if component["code"] in subassembly_codes:
				seen.setdefault(component["code"], set()).add(component["uom"])

	uoms, warnings = {}, []
	for code, values in seen.items():
		chosen = sorted(values)[0]
		if len(values) > 1:
			warnings.append(
				_("{0}: consumed in more than one UOM {1} — using {2}").format(
					code, sorted(values), chosen
				)
			)
		uoms[code] = chosen
	return uoms, warnings


def _order_products(products: list[dict], subassembly_codes: set[str]) -> tuple[list[dict], list[str]]:
	"""Children before parents, so a parent BOM can cost off its sub-assembly's BOM."""
	by_code = {product["code"]: product for product in products}
	ordered: list[dict] = []
	state: dict[str, int] = {}  # 0 = visiting, 1 = done
	warnings: list[str] = []

	def visit(code: str, trail: tuple[str, ...]):
		if state.get(code) == 1:
			return
		if state.get(code) == 0:
			warnings.append(_("Circular recipe: {0}").format(" -> ".join([*trail, code])))
			return
		state[code] = 0
		product = by_code[code]
		for component in product["components"]:
			child = component["code"]
			if child in subassembly_codes and child in by_code and child != code:
				visit(child, (*trail, code))
		state[code] = 1
		ordered.append(product)

	for product in products:
		visit(product["code"], ())

	return ordered, warnings


# ---------------------------------------------------------------- writing helpers


def _ensure_attribute(name: str, values: dict[str, str], dry_run: bool, report: dict):
	exists = frappe.db.exists("Item Attribute", name)
	if not exists:
		report["attributes"].setdefault("create", []).append(name)
		if dry_run:
			return
		doc = frappe.new_doc("Item Attribute")
		doc.attribute_name = name
		for value, abbr in values.items():
			doc.append("item_attribute_values", {"attribute_value": value, "abbr": abbr})
		doc.insert(ignore_permissions=True)
		return

	doc = frappe.get_doc("Item Attribute", name)
	present = {row.attribute_value for row in doc.item_attribute_values}
	missing = {value: abbr for value, abbr in values.items() if value not in present}
	if not missing:
		return

	report["attributes"].setdefault("add_values", []).append(f"{name}: {sorted(missing)}")
	if dry_run:
		return
	for value, abbr in missing.items():
		doc.append("item_attribute_values", {"attribute_value": value, "abbr": abbr})
	doc.save(ignore_permissions=True)


def _upsert_item(code: str, fields: dict, dry_run: bool, bucket: dict):
	"""Create the Item, or refresh only the fields this importer owns."""
	if not frappe.db.exists("Item", code):
		bucket.setdefault("create", []).append(code)
		if dry_run:
			return
		doc = frappe.new_doc("Item")
		doc.item_code = code
		for key, value in fields.items():
			if key == "attributes":
				for row in value:
					doc.append("attributes", row)
			else:
				doc.set(key, value)
		doc.insert(ignore_permissions=True)
		return

	doc = frappe.get_doc("Item", code)
	changes = {}
	for key in ("item_name", "valuation_rate", "item_group", "is_sales_item"):
		if key in fields and doc.get(key) != fields[key]:
			changes[key] = fields[key]

	# stock_uom cannot be changed once the item has moved; report instead of failing
	if fields.get("stock_uom") and doc.stock_uom != fields["stock_uom"]:
		bucket.setdefault("uom_mismatch", []).append(f"{code}: {doc.stock_uom} != {fields['stock_uom']}")

	if not changes:
		bucket.setdefault("unchanged", []).append(code)
		return

	bucket.setdefault("update", []).append(code)
	if dry_run:
		return
	for key, value in changes.items():
		doc.set(key, value)
	doc.save(ignore_permissions=True)


def _bom_uom(component, costs, sub_uoms):
	code = component["code"]
	if code in sub_uoms:
		return sub_uoms[code]
	if code in costs:
		return costs[code]["uom"]
	return component["uom"]


def _upsert_bom(code, components, costs, sub_uoms, context, dry_run, report):
	existing = frappe.get_all(
		"BOM", filters={"item": code, "docstatus": 1, "is_active": 1}, pluck="name"
	)

	usable = [component for component in components if flt(component["qty"]) > 0]
	skipped = [component["code"] for component in components if flt(component["qty"]) <= 0]
	if skipped:
		report["warnings"].append(
			_("{0}: component(s) {1} have qty 0 and were left out of the BOM").format(code, skipped)
		)
	if not usable:
		report["boms"].setdefault("no_components", []).append(code)
		return

	if existing and not context["replace_existing_bom"]:
		report["boms"].setdefault("skip_existing", []).append(f"{code} ({existing[0]})")
		return

	report["boms"].setdefault("replace" if existing else "create", []).append(code)
	if dry_run:
		return

	for name in existing:
		frappe.get_doc("BOM", name).cancel()

	bom = frappe.new_doc("BOM")
	bom.item = code
	bom.company = context["company"]
	bom.currency = context["currency"]
	bom.quantity = 1
	bom.is_active = 1
	bom.is_default = 1
	bom.rm_cost_as_per = "Valuation Rate"
	for component in usable:
		bom.append(
			"items",
			{
				"item_code": component["code"],
				"qty": flt(component["qty"]),
				"uom": _bom_uom(component, costs, sub_uoms),
			},
		)
	bom.insert(ignore_permissions=True)
	# submitting is what writes Item.default_bom — the whole point of the import
	bom.submit()


def _upsert_price(code: str, rate: float, context, dry_run: bool, report: dict):
	if not rate:
		report["prices"].setdefault("no_rate", []).append(code)
		return

	existing = frappe.get_all(
		"Item Price",
		filters={"item_code": code, "price_list": context["selling_price_list"], "selling": 1},
		fields=["name", "price_list_rate"],
		limit=1,
	)

	if not existing:
		report["prices"].setdefault("create", []).append(code)
		if dry_run:
			return
		doc = frappe.new_doc("Item Price")
		doc.item_code = code
		doc.price_list = context["selling_price_list"]
		doc.selling = 1
		doc.price_list_rate = rate
		doc.insert(ignore_permissions=True)
		return

	if flt(existing[0].price_list_rate) == flt(rate):
		report["prices"].setdefault("unchanged", []).append(code)
		return

	report["prices"].setdefault("update", []).append(code)
	if dry_run:
		return
	frappe.db.set_value("Item Price", existing[0].name, "price_list_rate", rate)


# ---------------------------------------------------------------- entry point


@frappe.whitelist()
def run_product_import(
	csv_text: str,
	dry_run: int = 1,
	company: str | None = None,
	selling_price_list: str = "Standard Selling",
	raw_material_group: str = "Raw Material",
	product_group: str = "Products",
	products_maintain_stock: int = 0,
	replace_existing_bom: int = 0,
):
	"""Import the mapping sheet. Returns a plan (dry_run) or a result log."""
	frappe.only_for("System Manager")

	dry_run = cint(dry_run)
	company = company or frappe.defaults.get_defaults().get("company")
	if not company:
		frappe.throw(_("No default Company — pass one explicitly."))

	context = {
		"company": company,
		"currency": frappe.db.get_value("Company", company, "default_currency"),
		"selling_price_list": selling_price_list,
		"raw_material_group": raw_material_group,
		"product_group": product_group,
		"products_maintain_stock": cint(products_maintain_stock),
		"replace_existing_bom": cint(replace_existing_bom),
	}

	report = {
		"dry_run": bool(dry_run),
		"context": context,
		"warnings": [],
		"errors": [],
		"attributes": {},
		"raw_materials": {},
		"templates": {},
		"sellables": {},
		"boms": {},
		"prices": {},
	}

	products = parse_mapping(csv_text)
	if not products:
		frappe.throw(_("No product rows found — is this the mapping sheet?"))

	plan = build_plan(products)
	costs, cost_warnings = _component_costs(products, plan["raw_material_codes"])
	sub_uoms, uom_warnings = _subassembly_uoms(products, plan["subassembly_codes"])
	ordered, order_warnings = _order_products(products, plan["subassembly_codes"])
	report["warnings"].extend(cost_warnings + uom_warnings + order_warnings)

	# --- preflight: anything missing here would fail mid-import
	for group in (raw_material_group, product_group):
		if not frappe.db.exists("Item Group", group):
			report["errors"].append(_("Item Group {0} does not exist").format(group))
	if not frappe.db.exists("Price List", selling_price_list):
		report["errors"].append(_("Price List {0} does not exist").format(selling_price_list))
	needed_uoms = (
		{entry["uom"] for entry in costs.values()} | set(sub_uoms.values()) | {DEFAULT_PRODUCT_UOM}
	)
	for uom in sorted(needed_uoms):
		if not frappe.db.exists("UOM", uom):
			report["errors"].append(_("UOM {0} does not exist").format(uom))

	report["summary"] = {
		"products_in_sheet": len(products),
		"families": len(plan["families"]),
		"templates": sum(1 for f in plan["families"] if f["is_template"]),
		"raw_materials": len(costs),
		"sub_assemblies": len(plan["subassembly_codes"]),
		"component_rows": sum(len(p["components"]) for p in products),
		"products_without_price": sum(1 for p in products if not p["harga_jual"]),
	}

	if report["errors"]:
		return report

	# --- attributes (values and abbreviations are learned from the sheet itself)
	attribute_values: dict[str, dict[str, str]] = {}
	for family in plan["families"]:
		if not family["is_template"]:
			continue
		values = attribute_values.setdefault(family["dimension"], {})
		for option in family["options"]:
			if option["value"]:
				values[option["value"]] = option["abbr"]

	for name, values in attribute_values.items():
		_ensure_attribute(name, values, dry_run, report)

	# --- raw materials (component codes that are not themselves products)
	for code, entry in costs.items():
		_upsert_item(
			code,
			{
				"item_name": entry["name"],
				"item_group": raw_material_group,
				"stock_uom": entry["uom"],
				"is_stock_item": 1,
				"is_purchase_item": 1,
				"is_sales_item": 0,
				"valuation_rate": entry["rate"],
			},
			dry_run,
			report["raw_materials"],
		)

	# --- templates, then every sellable item (codes used verbatim from the sheet)
	family_of: dict[str, dict] = {}
	for family in plan["families"]:
		for option in family["options"]:
			family_of[option["code"]] = family

		if not family["is_template"]:
			continue
		_upsert_item(
			family["base"],
			{
				"item_name": family["produk"],
				"item_group": product_group,
				"stock_uom": DEFAULT_PRODUCT_UOM,
				"is_stock_item": context["products_maintain_stock"],
				"is_sales_item": 1,
				"is_purchase_item": 0,
				"has_variants": 1,
				"variant_based_on": "Item Attribute",
				"attributes": [{"attribute": family["dimension"]}],
			},
			dry_run,
			report["templates"],
		)

	for product in ordered:
		code = product["code"]
		family = family_of[code]

		fields = {
			"item_group": product_group,
			# a sub-assembly is consumed in the UOM the sheet draws it in
			"stock_uom": sub_uoms.get(code, DEFAULT_PRODUCT_UOM),
			"is_stock_item": context["products_maintain_stock"],
			"is_sales_item": 1,
			"is_purchase_item": 0,
		}
		if family["is_template"]:
			fields["item_name"] = f"{family['produk']} - {product['value']}"
			fields["variant_of"] = family["base"]
			fields["attributes"] = [
				{"attribute": family["dimension"], "attribute_value": product["value"]}
			]
		else:
			fields["item_name"] = family["produk"]

		# one savepoint per product: a product that fails is undone on its own and
		# the rest of the sheet still lands, since the import is re-runnable
		save_point = "imf_" + "".join(c if c.isalnum() else "_" for c in code)
		if not dry_run:
			frappe.db.savepoint(save_point)
		try:
			_upsert_item(code, fields, dry_run, report["sellables"])
			_upsert_bom(code, product["components"], costs, sub_uoms, context, dry_run, report)
			_upsert_price(code, product["harga_jual"], context, dry_run, report)
		except Exception as exc:
			report["errors"].append(f"{code}: {exc}")
			if not dry_run:
				frappe.db.rollback(save_point=save_point)

	return report


# ---------------------------------------------------------------- purge


@frappe.whitelist()
def purge_catalog(dry_run: int = 1, confirm: str | None = None):
	"""Delete every Item Price, BOM and Item so a sheet can be re-imported clean.

	Destructive and only meant for a site with no real transactions behind it: pass
	confirm="HAPUS SEMUA" to actually run. BOMs come down first (cancel, then delete,
	repeatedly — a BOM used by another BOM refuses to go until its parent is gone),
	then variants before their templates.
	"""
	frappe.only_for("System Manager")
	dry_run = cint(dry_run)

	report = {
		"dry_run": bool(dry_run),
		"before": {
			"items": frappe.db.count("Item"),
			"boms": frappe.db.count("BOM"),
			"item_prices": frappe.db.count("Item Price"),
		},
		"errors": [],
	}

	if dry_run:
		return report

	if confirm != "HAPUS SEMUA":
		frappe.throw(_('Pass confirm="HAPUS SEMUA" to run the purge.'))

	for name in frappe.get_all("Item Price", pluck="name"):
		frappe.delete_doc("Item Price", name, force=1, ignore_permissions=True)

	# parents release their children only once they are gone themselves
	for _pass in range(6):
		remaining = frappe.get_all("BOM", pluck="name")
		if not remaining:
			break
		progressed = False
		for name in remaining:
			try:
				doc = frappe.get_doc("BOM", name)
				if doc.docstatus == 1:
					doc.cancel()
				frappe.delete_doc("BOM", name, force=1, ignore_permissions=True)
				progressed = True
			except Exception:
				continue
		if not progressed:
			break

	# variants first: a template refuses to go while a variant still points at it
	for pluck in (
		frappe.get_all("Item", filters={"variant_of": ["!=", ""]}, pluck="name"),
		frappe.get_all("Item", pluck="name"),
	):
		for name in pluck:
			try:
				frappe.delete_doc("Item", name, force=1, ignore_permissions=True)
			except Exception as exc:
				report["errors"].append(f"{name}: {exc}")

	report["after"] = {
		"items": frappe.db.count("Item"),
		"boms": frappe.db.count("BOM"),
		"item_prices": frappe.db.count("Item Price"),
	}
	return report
