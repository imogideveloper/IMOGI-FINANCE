# Copyright (c) 2026, Imogi and contributors
"""Name a BOM after the item it makes, not after that item's code.

ERPNext names a BOM `BOM-<item code>-<index>`, so the recipe for PAKET KOMPLIT - IKAN LELE GORENG
(Nasi Putih) is filed as "BOM-PLT-038-STD-001" — a name nobody can read off a list. Named after the
item instead it reads "BOM-PAKET KOMPLIT - IKAN LELE GORENG (Nasi Putih)", and picking the right
recipe out of a hundred stops being a lookup exercise.

New BOMs get the name through override_doctype_class; `rename_existing()` brings over the ones
already there, with frappe.rename_doc carrying every link along (29 fields point at BOM, from
Item.default_bom to BOM Item.bom_no).

Nothing else keys off the BOM name: the item is held in `item`, and parents refer to a sub-assembly
through `bom_no`, which the rename follows.
"""

import re

import frappe
from erpnext.manufacturing.doctype.bom.bom import BOM
from frappe.model.naming import append_number_if_name_exists

PREFIX = "BOM-"
MAX_NAME = 140  # the name column's width
SUFFIX_ROOM = 5  # left free so a "-2" can still be appended to the longest name


def label_for(item_code: str, item_name: str | None = None) -> str:
	"""`BOM-<item name>`, trimmed to fit the name column."""
	label = (item_name or frappe.db.get_value("Item", item_code, "item_name") or item_code or "").strip()
	# "<" and ">" are the only characters frappe refuses in a document name (naming.validate_name)
	label = label.replace("<", "").replace(">", "")
	label = re.sub(r"\s+", " ", label)
	return (PREFIX + label)[: MAX_NAME - SUFFIX_ROOM].strip()


class IMOGIBOM(BOM):
	def autoname(self):
		# item_name is fetched from the Item during validate, which runs after naming, so it is
		# read straight from the Item when the field is still empty
		self.name = append_number_if_name_exists("BOM", label_for(self.item, self.item_name))


@frappe.whitelist()
def rename_existing(dry_run: int = 1, limit: int | None = None) -> dict:
	"""Rename the BOMs made before this, item name by item name.

	Returns the plan when dry_run (the default), so the renames can be read before they happen.
	"""
	frappe.only_for("System Manager")
	dry_run = frappe.utils.cint(dry_run)

	taken = set(frappe.get_all("BOM", pluck="name"))
	plan, skipped = [], []

	for row in frappe.get_all("BOM", fields=["name", "item"], order_by="name"):
		target = label_for(row.item)
		if target == row.name:
			continue
		if target in taken:
			# two items sharing a name: leave the second one alone rather than invent a suffix
			# that would make the pair harder to tell apart than the codes already do
			skipped.append({"name": row.name, "wanted": target, "why": "nama sudah dipakai"})
			continue
		taken.discard(row.name)
		taken.add(target)
		plan.append({"from": row.name, "to": target})

	if limit:
		plan = plan[: frappe.utils.cint(limit)]

	renamed = []
	if not dry_run:
		for step in plan:
			frappe.rename_doc("BOM", step["from"], step["to"], force=True, show_alert=False)
			# BOM.validate derives route from the name; nothing recomputes it on a rename
			frappe.db.set_value(
				"BOM",
				step["to"],
				"route",
				frappe.scrub(step["to"]).replace("_", "-"),
				update_modified=False,
			)
			frappe.cache().hdel("bom_children", step["from"])
			renamed.append(step)
		frappe.db.commit()

	return {
		"dry_run": bool(dry_run),
		"total": frappe.db.count("BOM"),
		"planned": len(plan),
		"renamed": len(renamed),
		"skipped": skipped,
		"sample": plan[:10],
	}
