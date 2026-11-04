# Copyright (c) 2026, Imogi and contributors
"""Saved configurations for the Export Data dialog (public/js/data_exporter_fluent.js).

Picking which of a doctype's 100+ columns to export is work, and the dialog forgets it the
moment it closes. A template keeps one such choice — the columns, the file type, the scope
and (only if asked for) the filters — under a name, so the next export is one click and the
previous one is not lost when a different export is needed.

Visibility is deliberately site-wide: these are team recipes ("Harga Jual", "Stok Opname"),
not private settings, and a cashier should be able to use the one an admin prepared. Writing
is narrower: a template may only be overwritten or deleted by whoever made it, or by a System
Manager. That is enforced here rather than by the doctype's permissions, which grant "All"
only read + create — so the only way to change someone else's template is this module.
"""

import json

import frappe
from frappe import _
from frappe.utils import cint

DOCTYPE = "IMOGI Export Template"
SCOPES = ("all", "by_filter", "5_records", "blank_template")
FILE_TYPES = ("CSV", "Excel")


def _guard(ref_doctype: str) -> str:
	ref_doctype = (ref_doctype or "").strip()
	if not ref_doctype or not frappe.db.exists("DocType", ref_doctype):
		frappe.throw(_("DocType {0} tidak ditemukan").format(ref_doctype or "?"))
	# a template is only a list of column names, but naming a doctype's columns is still
	# telling: offer it only to someone already allowed to read that doctype
	frappe.has_permission(ref_doctype, "read", throw=True)
	return ref_doctype


def _may_write(owner: str) -> bool:
	return owner == frappe.session.user or "System Manager" in frappe.get_roles()


def _parse(value, fallback):
	if value is None or value == "":
		return fallback
	if isinstance(value, (dict, list)):
		return value
	try:
		parsed = json.loads(value)
	except (TypeError, ValueError):
		return fallback
	return parsed if isinstance(parsed, type(fallback)) else fallback


def _clean_fields(ref_doctype: str, value) -> dict:
	"""{key: [fieldname, ...]} limited to the parent doctype and its own child tables.

	The keys are what `download_template` expects: the doctype itself for its own fields and
	a child table's *fieldname* for that table's. Anything else is dropped rather than passed
	on, so a hand-edited template cannot aim the export at an unrelated doctype.
	"""
	raw = _parse(value, {})
	meta = frappe.get_meta(ref_doctype)
	allowed = {ref_doctype} | {df.fieldname for df in meta.get_table_fields()}
	cleaned = {}
	for key, values in raw.items():
		if key not in allowed or not isinstance(values, list):
			continue
		names = [v for v in values if isinstance(v, str) and v.replace("_", "").isalnum()]
		if names:
			# dict preserves insertion order, which is the order the columns come out in
			cleaned[key] = list(dict.fromkeys(names))
	return cleaned


def _clean_filters(value) -> list:
	raw = _parse(value, [])
	cleaned = []
	for row in raw:
		if isinstance(row, (list, tuple)) and 3 <= len(row) <= 4:
			cleaned.append(list(row)[:4])
	return cleaned


@frappe.whitelist()
def get_templates(ref_doctype: str) -> list:
	ref_doctype = _guard(ref_doctype)
	rows = frappe.get_all(
		DOCTYPE,
		filters={"ref_doctype": ref_doctype},
		fields=[
			"name",
			"template_name",
			"file_type",
			"export_scope",
			"export_fields",
			"export_filters",
			"field_count",
			"owner",
			"modified",
		],
		order_by="template_name asc",
	)
	for row in rows:
		row["can_write"] = _may_write(row["owner"])
		row["owner_name"] = frappe.db.get_value("User", row["owner"], "full_name") or row["owner"]
	return rows


@frappe.whitelist()
def save_template(
	ref_doctype: str,
	template_name: str,
	file_type: str = "CSV",
	export_scope: str = "all",
	export_fields=None,
	export_filters=None,
	overwrite=0,
) -> dict:
	"""Create or overwrite one template.

	A name already in use is reported back as {"exists": True} instead of raising: the dialog
	then asks whether to overwrite and calls again with overwrite=1. An error there would put
	a traceback in front of the user for something that is a plain question.
	"""
	ref_doctype = _guard(ref_doctype)
	template_name = (template_name or "").strip()
	if not template_name:
		frappe.throw(_("Nama template tidak boleh kosong"))

	fields = _clean_fields(ref_doctype, export_fields)
	if not fields:
		frappe.throw(_("Pilih dulu kolom yang mau diekspor, baru simpan sebagai template"))
	filters = _clean_filters(export_filters)

	payload = {
		"file_type": file_type if file_type in FILE_TYPES else "CSV",
		"export_scope": export_scope if export_scope in SCOPES else "all",
		"export_fields": frappe.as_json(fields),
		"export_filters": frappe.as_json(filters) if filters else "",
	}

	name = frappe.db.get_value(DOCTYPE, {"ref_doctype": ref_doctype, "template_name": template_name})
	if name:
		owner = frappe.db.get_value(DOCTYPE, name, "owner")
		if not _may_write(owner):
			frappe.throw(
				_("Template “{0}” dibuat oleh {1}, jadi hanya dia atau System Manager yang bisa mengubahnya").format(
					template_name, owner
				),
				frappe.PermissionError,
			)
		if not cint(overwrite):
			return {"exists": True, "name": name, "template_name": template_name, "owner": owner}
		doc = frappe.get_doc(DOCTYPE, name)
		doc.update(payload)
		# "All" has read + create only; the owner check above is what authorises this
		doc.save(ignore_permissions=True)
		action = "updated"
	else:
		doc = frappe.get_doc(
			{"doctype": DOCTYPE, "ref_doctype": ref_doctype, "template_name": template_name, **payload}
		)
		doc.insert()
		action = "created"

	return {
		"action": action,
		"name": doc.name,
		"template_name": doc.template_name,
		"field_count": doc.field_count,
		"with_filters": bool(filters),
	}


@frappe.whitelist()
def delete_template(name: str) -> dict:
	row = frappe.db.get_value(DOCTYPE, name, ["ref_doctype", "owner", "template_name"], as_dict=True)
	if not row:
		frappe.throw(_("Template tidak ditemukan"))
	_guard(row.ref_doctype)
	if not _may_write(row.owner):
		frappe.throw(
			_("Template “{0}” dibuat oleh {1}, jadi hanya dia atau System Manager yang bisa menghapusnya").format(
				row.template_name, row.owner
			),
			frappe.PermissionError,
		)
	frappe.delete_doc(DOCTYPE, name, ignore_permissions=True)
	return {"deleted": name, "template_name": row.template_name}
