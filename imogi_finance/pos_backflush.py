# Copyright (c) 2026, Imogi and contributors
"""Take a POS sale's ingredients out of stock.

What the till sells is not what the warehouse holds. ADD ON POPPING LYCHEE has no stock of its own —
163 of the 164 sellable items are non-stock — and what sits in the outlet is the 30 grams of POPPING
LYCHEE it is made from. ERPNext will not join those two by itself: a BOM belongs to manufacturing, and
a Sales or POS Invoice deducts the item it sold, never that item's ingredients. Left alone the whole
catalogue sells without moving a gram, which is exactly what the Stock Ledger was showing.

So a submitted POS Invoice issues its own ingredients here. For every line whose item has a default
BOM, the BOM's **exploded** items are taken — sub-recipes resolved the whole way down, so a PAKET
KOMPLIT reaches the rice and the fish instead of stopping at a sub-recipe that holds no stock itself —
scaled by how much was sold, and collected into one Material Issue out of the outlet's warehouse.

Cancelling the invoice cancels that issue, so a voided sale puts the ingredients back.

The cost lands in **cost of goods sold**, not in Stock Adjustment, which is where a Material Issue
would put it by default — see expense_account_for().

Two things worth knowing before the first busy day:

* The warehouse is the one on the **POS Profile**. Every profile currently points at Goods In Transit,
  which holds nothing — each needs its own outlet warehouse (DS00/STOCK and so on) or no sale can be
  completed at all.
* Stock Settings has **Allow Negative Stock off**, so a sale whose ingredients have run out cannot be
  submitted. That keeps stock honest and stops the till; turning it on reverses that trade.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt

SOURCE_DOCTYPE = "POS Invoice"
LINK_FIELD = "imogi_pos_invoice"
# a value below this is rounding noise from the recipe arithmetic, not an ingredient
MIN_QTY = 0.000001


def on_submit(doc, method=None):
	issue_ingredients(doc)


def on_cancel(doc, method=None):
	"""A voided sale puts its ingredients back."""
	for name in _issues_of(doc.name):
		entry = frappe.get_doc("Stock Entry", name)
		if entry.docstatus == 1:
			entry.flags.ignore_permissions = True
			entry.cancel()


def _issues_of(invoice: str) -> list:
	return frappe.get_all(
		"Stock Entry", filters={LINK_FIELD: invoice, "docstatus": ["<", 2]}, pluck="name"
	)


def bundle_parents(doc) -> set:
	"""The invoice's lines that are Product Bundles -- their packed_items stand in for them."""
	codes = {line.item_code for line in (doc.get("items") or [])}
	if not codes:
		return set()
	return set(
		frappe.get_all(
			"Product Bundle",
			filters={"new_item_code": ["in", list(codes)], "disabled": 0},
			pluck="new_item_code",
		)
	)


def consumed_lines(doc):
	"""(item_code, quantity sold in stock units) for everything whose recipe this sale consumes.

	A Product Bundle's own line is skipped and its packed_items taken instead: those ARE the bundle,
	and counting both would issue every ingredient twice. Packed Item carries no stock_qty of its
	own, so its stock quantity is qty x conversion_factor.
	"""
	bundles = bundle_parents(doc)
	for line in doc.get("items") or []:
		if line.item_code in bundles:
			continue
		yield line.item_code, flt(line.get("stock_qty")) or flt(line.get("qty"))
	for line in doc.get("packed_items") or []:
		yield line.item_code, flt(line.get("qty")) * (flt(line.get("conversion_factor")) or 1.0)


def ingredients_of(doc) -> dict:
	"""{(item_code, uom): qty} the sale consumes, recipes resolved to raw materials.

	Read from BOM Explosion Item rather than BOM Item: a line whose recipe is built from sub-recipes
	would otherwise ask for a sub-recipe the warehouse has never held.
	"""
	need: dict = {}
	for item_code, sold in consumed_lines(doc):
		bom = frappe.db.get_value("Item", item_code, "default_bom")
		if not bom:
			# a plain stock item: ERPNext's own update_stock already moves it
			continue
		made = flt(frappe.db.get_value("BOM", bom, "quantity")) or 1.0
		if not sold:
			continue
		for row in frappe.get_all(
			"BOM Explosion Item", filters={"parent": bom}, fields=["item_code", "stock_qty", "stock_uom"]
		):
			key = (row.item_code, row.stock_uom)
			need[key] = need.get(key, 0.0) + flt(row.stock_qty) * sold / made
	return {key: qty for key, qty in need.items() if qty > MIN_QTY}


def expense_account_for(item_code: str, company: str) -> str | None:
	"""Where the cost of these ingredients lands: cost of goods sold, not Stock Adjustment.

	A Material Issue values its expense against the company's `stock_adjustment_account`, which is
	right for a stocktake correction and wrong for a sale — these ingredients were consumed to make
	something a customer bought, so they are cost of goods sold. The Item's own default is asked
	first: this chart has a COGS account per business line (F&B, POLT, Voucher Game, Electronic), so
	pointing an outlet's items at a different one must not need a change here.
	"""
	account = frappe.db.get_value(
		"Item Default", {"parent": item_code, "company": company}, "expense_account"
	)
	return account or frappe.db.get_value("Company", company, "default_expense_account")


def issue_ingredients(doc):
	need = ingredients_of(doc)
	if not need:
		return
	if _issues_of(doc.name):
		# submitted again after a cancel: its ingredients are already out
		return

	warehouse = frappe.db.get_value("POS Profile", doc.pos_profile, "warehouse") if doc.pos_profile else None
	if not warehouse:
		frappe.throw(
			_("POS Profile {0} has no warehouse, so the ingredients of this sale cannot be taken out of stock.").format(
				frappe.bold(doc.pos_profile or "-")
			),
			title=_("Outlet Warehouse Missing"),
		)

	# Stock Entry Detail makes the cost centre mandatory and fills in no default of its own, so the
	# outlet's own centre is used, then the invoice's, then the company's — without one, every sale
	# would stop at submit with "Cost Center is mandatory for Item ..."
	cost_center = (
		frappe.db.get_value("POS Profile", doc.pos_profile, "cost_center")
		or doc.get("cost_center")
		or frappe.db.get_value("Company", doc.company, "cost_center")
	)

	entry = frappe.new_doc("Stock Entry")
	entry.stock_entry_type = "Material Issue"
	entry.purpose = "Material Issue"
	entry.company = doc.company
	entry.posting_date = doc.posting_date
	entry.posting_time = doc.posting_time
	entry.set_posting_time = 1
	entry.set(LINK_FIELD, doc.name)
	entry.remarks = _("Bahan baku penjualan POS {0}").format(doc.name)
	for (item_code, uom), qty in need.items():
		row = {
			"item_code": item_code,
			"qty": qty,
			"uom": uom,
			"stock_uom": uom,
			"conversion_factor": 1,
			"s_warehouse": warehouse,
			"cost_center": cost_center,
		}
		expense_account = expense_account_for(item_code, doc.company)
		if expense_account:
			row["expense_account"] = expense_account
		else:
			# ERPNext will fall back to the stock adjustment account, which is how the cost of a
			# sale ended up outside cost of goods sold once already. Selling must not stop for it,
			# but it must not pass unrecorded either.
			frappe.log_error(
				message=_(
					"{0}: no expense account for {1} — neither its Item Default nor {2}'s Default Expense Account "
					"is set, so its cost will post to Stock Adjustment instead of cost of goods sold."
				).format(doc.name, item_code, doc.company),
				title="POS backflush: expense account missing",
			)
		entry.append("items", row)

	entry.flags.ignore_permissions = True
	entry.insert()
	entry.submit()
	return entry.name


@frappe.whitelist()
def preview(invoice: str) -> list:
	"""What a sale would take out of stock, and whether the outlet has it. Read-only."""
	doc = frappe.get_doc(SOURCE_DOCTYPE, invoice)
	doc.check_permission("read")
	warehouse = frappe.db.get_value("POS Profile", doc.pos_profile, "warehouse") if doc.pos_profile else None
	out = []
	for (item_code, uom), qty in ingredients_of(doc).items():
		on_hand = frappe.db.get_value("Bin", {"item_code": item_code, "warehouse": warehouse}, "actual_qty")
		out.append(
			{
				"item_code": item_code,
				"item_name": frappe.db.get_value("Item", item_code, "item_name"),
				"uom": uom,
				"qty": qty,
				"warehouse": warehouse,
				"on_hand": flt(on_hand),
				"enough": flt(on_hand) >= qty or bool(cint(frappe.db.get_single_value("Stock Settings", "allow_negative_stock"))),
			}
		)
	return sorted(out, key=lambda row: row["item_code"])


@frappe.whitelist()
def health(pos_profile: str | None = None) -> list:
	"""The settings this feature silently depends on, checked.

	Every failure seen so far came from master data, not from code: a POS Profile pointing at a
	warehouse that holds nothing, a company with no default expense account, an item sold with
	neither stock nor a recipe. None of those announce themselves — the sale simply goes through
	and the ledger is quietly wrong. This lists them so they can be seen before a shift, not
	reconstructed from a Trial Balance afterwards.
	"""
	out = []

	profiles = (
		[frappe.db.get_value("POS Profile", pos_profile, ["name", "warehouse", "company"], as_dict=True)]
		if pos_profile
		else frappe.get_all("POS Profile", fields=["name", "warehouse", "company"])
	)
	for profile in filter(None, profiles):
		if not profile.warehouse:
			out.append({"level": "error", "what": profile.name, "say": _("No warehouse set: sales here cannot take ingredients out of stock.")})
			continue
		if "transit" in (profile.warehouse or "").lower():
			out.append({"level": "error", "what": profile.name, "say": _("Warehouse is {0}, which holds no outlet stock.").format(profile.warehouse)})

	company = frappe.defaults.get_user_default("Company") or frappe.db.get_value("POS Profile", pos_profile, "company")
	if company and not frappe.db.get_value("Company", company, "default_expense_account"):
		out.append({"level": "error", "what": company, "say": _("No Default Expense Account: ingredient cost will post to Stock Adjustment, not cost of goods sold.")})

	# An item that is neither stocked nor made from a recipe can be sold forever without moving
	# anything. A variant *template* is not one of those: the POS card opens a size picker and it is
	# the variant that reaches the cart, so the template never needs a recipe of its own. Counting
	# templates here reported 36 problems where there were none — and a check that cries wolf is
	# worse than no check, because people learn to scroll past it.
	orphans = frappe.db.sql(
		"""select count(*) from `tabItem`
		where is_sales_item = 1 and disabled = 0 and is_stock_item = 0 and has_variants = 0
		  and (default_bom is null or default_bom = '')"""
	)[0][0]
	if orphans:
		out.append({"level": "warn", "what": _("{0} items").format(orphans), "say": _("Sold but neither stocked nor built from a BOM, so they never move stock.")})

	# the real risk the templates were hiding: a size that can be ordered but has no recipe behind it
	variants = frappe.db.sql(
		"""select count(*) from `tabItem`
		where is_sales_item = 1 and disabled = 0 and variant_of is not null and variant_of != ''
		  and (default_bom is null or default_bom = '')"""
	)[0][0]
	if variants:
		out.append({"level": "error", "what": _("{0} variants").format(variants), "say": _("Orderable sizes with no BOM: selling them takes nothing out of stock.")})

	return out
