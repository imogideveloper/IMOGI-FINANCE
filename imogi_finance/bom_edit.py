# Copyright (c) 2026, Imogi and contributors
"""Edit a submitted BOM in place: the recipe is corrected on the BOM itself, no amendment, no copy.

ERPNext locks a submitted BOM's component rows, and for a good reason: total_cost,
raw_material_cost and the Exploded Items table are worked out in validate(), which frappe runs on
save and on submit but *not* on update-after-submit. Rows opened without more would therefore be
saved against figures belonging to the recipe as it used to be, and every BOM that includes this
one as a sub-assembly would keep the old composition too.

So two things happen here, and neither is optional:

1. enable_inline_edit() marks the components grid allow_on_submit, along with every column in it
   and the totals the form recalculates while a row is edited. Locking any one of those only
   produces "Not allowed to change ... after submission" on an ordinary edit.
2. recompute() runs validate() again after the save and writes what it produced — so an edit after
   submit means exactly what the same edit before submit would have meant — and then does the same
   for every BOM standing above this one, because a sub-assembly's new recipe has to reach the
   parents that explode it.

The BOM keeps its name and its history of changes stays in the Version log, as for any other
document edited in place.
"""

import frappe

DOCTYPE = "BOM"
ROW_DOCTYPE = "BOM Item"

# every column of the components grid. The grid edits a row as a whole and the client fills in
# stock_qty / amount from a changed qty before it posts, so these travel together or not at all.
ROW_FIELDS = (
	"item_code",
	"item_name",
	"operation",
	"operation_row_id",
	"do_not_explode",
	"bom_no",
	"source_warehouse",
	"allow_alternative_item",
	"is_stock_item",
	"description",
	"image",
	"qty",
	"uom",
	"stock_qty",
	"stock_uom",
	"conversion_factor",
	"rate",
	"base_rate",
	"amount",
	"base_amount",
	"qty_consumed_per_unit",
	"has_variants",
	"include_item_in_manufacturing",
	"original_item",
	"sourced_by_supplier",
	"is_sub_assembly_item",
	"is_phantom_item",
)

# derived totals the form recomputes as rows change; recompute() writes them again from the rows
TOTAL_FIELDS = (
	"raw_material_cost",
	"base_raw_material_cost",
	"operating_cost",
	"base_operating_cost",
	"operating_cost_per_bom_quantity",
	"scrap_material_cost",
	"base_scrap_material_cost",
	"secondary_items_cost",
	"base_secondary_items_cost",
	"total_cost",
	"base_total_cost",
	"process_loss_qty",
)


def enable_inline_edit():
	"""Open the components grid of a submitted BOM. Property setters, so a migrate keeps them."""
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	targets = [(DOCTYPE, "items")]
	targets += [(DOCTYPE, fieldname) for fieldname in TOTAL_FIELDS]
	targets += [(ROW_DOCTYPE, fieldname) for fieldname in ROW_FIELDS]

	for doctype, fieldname in targets:
		if not frappe.get_meta(doctype).get_field(fieldname):
			# a field ERPNext has since renamed: skip it rather than fail the whole setup
			continue
		make_property_setter(
			doctype, fieldname, "allow_on_submit", 1, "Check", validate_fields_for_doctype=False
		)

	frappe.clear_cache(doctype=DOCTYPE)
	frappe.clear_cache(doctype=ROW_DOCTYPE)


def recompute(doc, method=None):
	"""Re-run validate() after an in-place edit, then the same for every BOM above this one."""
	if frappe.flags.get("imogi_bom_recompute"):
		# a parent being refreshed further down; its own cascade is handled by the loop below
		return
	frappe.flags.imogi_bom_recompute = True
	try:
		_refresh(doc)
		_cascade(doc.name, {doc.name})
	finally:
		frappe.flags.imogi_bom_recompute = False


def _refresh(doc):
	"""validate() again, and write what it produced."""
	doc.validate()
	# validate() explodes the rows (update_exploded_items) before it refreshes their stock_qty
	# (update_stock_qty), so a row whose quantity just changed is exploded at the quantity it used
	# to have. On an ordinary save the form has already filled stock_qty in and the order never
	# shows; reached any other way — this hook, the API, an import — it does. Build them once more
	# now that stock_qty is current, so the answer does not depend on who set what first.
	doc.update_exploded_items(save=False)
	# validate() has just rewritten fields that are not open after submit — the costs, the exploded
	# rows. This write is ours and not the user's, so it is exempt from that check.
	doc.flags.ignore_validate_update_after_submit = True
	doc.db_update()
	# not db_update_all: update_children() is what drops the exploded rows of the old recipe and
	# inserts the new ones, instead of only rewriting the rows that happen to still be there
	doc.update_children()
	# BOM.on_update drops this whenever the components move; nothing runs it after submit
	frappe.cache().hdel("bom_children", doc.name)
	doc.clear_cache()


def _parents(name: str) -> list:
	"""The active submitted BOMs that use this one as a sub-assembly."""
	return frappe.db.sql_list(
		"""
		select distinct bi.parent
		from `tabBOM Item` bi
		inner join `tabBOM` b on b.name = bi.parent
		where bi.bom_no = %s and bi.docstatus = 1 and bi.parenttype = 'BOM'
		  and b.docstatus = 1 and b.is_active = 1
		""",
		name,
	)


def _cascade(name: str, seen: set):
	"""Carry a changed recipe up the tree.

	A parent explodes this BOM into its own Exploded Items and prices the row from its unit cost, so
	both go stale the moment the components here move. `seen` guards against a BOM that, through a
	loop ERPNext's own check_recursion missed, would otherwise refresh itself forever.
	"""
	for parent in _parents(name):
		if parent in seen:
			continue
		seen.add(parent)
		_refresh(frappe.get_doc(DOCTYPE, parent))
		_cascade(parent, seen)
