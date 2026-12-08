# Copyright (c) 2026, Imogi and contributors
"""One queue for every kind of approval.

Each request type already knows how to approve itself, but each lives on its own list view, so an
approver had to remember which lists to open and open them one by one. Nothing here changes a
decision or who may make it -- it gathers the documents already waiting and calls the same methods
the forms call.

Two rules this follows:

- **The engine stays the authority.** Approve and reject go through each doctype's own method, which
  calls `approval.check_approver()`. This module never writes a status itself, so a page that has
  drifted out of date cannot approve something it had no right to.
- **Showing is not permitting.** The list is built with `frappe.get_all`, so a user only ever sees
  documents they may read; the buttons are then enabled only for the person whose turn it is. The
  server refuses either way -- the greying out is courtesy, not security.
"""

from __future__ import annotations

import json

import frappe
from frappe import _
from frappe.utils import flt, get_fullname

PENDING = "Pending Approval"

# Internal Charge keeps no approval fields of its own: each line carries its own route and level, so
# it is gathered separately (see _internal_charge_rows).
INTERNAL_CHARGE = "Internal Charge"

# Purchases are approved through a module, not a document method.
PURCHASES = ("Purchase Order", "Request for Quotation")


def _spec(doctype, label, icon, amount=None, date=None, party=None, party_label=None, extra=None, docstatus=1, filters=None):
	return {
		"doctype": doctype,
		"label": label,
		"icon": icon,
		"amount": amount,
		"date": date,
		"party": party,
		"party_label": party_label,
		"extra": extra or [],
		# the docstatus a document of this kind is pending in: a draft for the kinds approved before they are
		# submitted (a Bank Entry journal), submitted for every other
		"docstatus": docstatus,
		# what narrows a shared doctype down to the documents this queue is for (a journal's voucher_type)
		"filters": filters or {},
	}


# The order here is the order of the queue list on the page: what people deal with most, first.
QUEUES = [
	_spec("Expense Request", "Expense Request", "money-coins-1",
	      amount="grand_total", party="supplier", party_label="Supplier"),
	_spec("Administrative Payment Voucher", "Administrative Payment Voucher", "payment",
	      amount="total", date="posting_date", party="party", party_label="Pihak"),
	_spec("Additional Budget Request", "Additional Budget Request", "add-round",
	      amount="amount", date="posting_date", extra=["account"]),
	_spec("Budget Reclass Request", "Budget Reclass Request", "sync",
	      amount="amount", date="posting_date", extra=["from_cost_center"]),
	_spec(INTERNAL_CHARGE, "Internal Charge Request", "share",
	      amount="total", date="posting_date", extra=["expense_account"]),
	_spec("Transfer Application", "Transfer Application", "right",
	      amount="total", date="posting_date", extra=["purpose"]),
	_spec("Purchase Order", "Purchase Order", "shopping-cart",
	      amount="grand_total", date="transaction_date", party="supplier", party_label="Supplier"),
	_spec("Request for Quotation", "Request for Quotation", "file",
	      date="transaction_date"),
	# approved as a draft, and submitted once approved (bank_entry_approval.py)
	_spec("Journal Entry", "Bank Entry", "payment",
	      amount="total_debit", date="posting_date", docstatus=0,
	      filters={"voucher_type": "Bank Entry"}, extra=["voucher_type"]),
]

# Both spellings exist: the documents in approval.OWN_STATUS carry the approval in `status`, the rest
# in `approval_status` beside ERPNext's own status.
OWN_STATUS = {
	"Expense Request",
	"Administrative Payment Voucher",
	"Additional Budget Request",
	"Budget Reclass Request",
	"Transfer Application",
	INTERNAL_CHARGE,
}


def _status_field(doctype):
	return "status" if doctype in OWN_STATUS else "approval_status"


def _exists(doctype):
	return bool(frappe.db.exists("DocType", doctype))


# `name`, `owner` and friends are columns on every table but are not DocFields, so `meta.has_field`
# says no to them. Dropping them silently produced rows without a `name`, which only showed up on the
# two doctypes that actually had something pending.
STANDARD_FIELDS = {"name", "owner", "modified", "modified_by", "creation", "docstatus", "idx"}


def _fields_present(doctype, wanted):
	"""Only the fields this site actually has -- a missing one would make the whole query fail."""
	meta = frappe.get_meta(doctype)
	return [f for f in wanted if f and (f in STANDARD_FIELDS or meta.has_field(f))]


def _date_field(spec):
	"""The spec's date field, else the first date-ish field the doctype does have."""
	meta = frappe.get_meta(spec["doctype"])
	if spec["date"] and meta.has_field(spec["date"]):
		return spec["date"]
	for guess in ("posting_date", "transaction_date", "date", "required_by", "schedule_date"):
		if meta.has_field(guess):
			return guess
	return None


def _readable_queues():
	return [q for q in QUEUES if _exists(q["doctype"]) and frappe.has_permission(q["doctype"], "read")]


# --------------------------------------------------------------------------- reading


def _rows_for(spec, user):
	"""Pending documents of one kind, as the page's cards."""
	doctype = spec["doctype"]
	if doctype == INTERNAL_CHARGE:
		return _internal_charge_rows(spec, user)

	status_field = _status_field(doctype)
	date_field = _date_field(spec)
	fields = _fields_present(doctype, [
		"name", "owner", "modified", "company", "cost_center", "requested_by", "title",
		"currency", "current_level", spec["amount"], date_field, spec["party"],
		"level_1_user", "level_2_user", "level_3_user", *spec["extra"],
	])
	rows = frappe.get_all(
		doctype,
		filters={"docstatus": spec["docstatus"], status_field: PENDING, **spec["filters"]},
		fields=list(dict.fromkeys(fields)),
		order_by="modified desc",
		limit_page_length=0,
	)

	out = []
	for row in rows:
		level = int(row.get("current_level") or 0)
		waiting = row.get("level_{0}_user".format(level)) if level else None
		out.append(_card(spec, row, level, waiting, user, date_field))
	return out


def _internal_charge_rows(spec, user):
	"""Internal Charge approves line by line: the route lives on each line, not on the document."""
	date_field = _date_field(spec)
	fields = _fields_present(spec["doctype"], [
		"name", "owner", "modified", "company", "requested_by", "currency",
		spec["amount"], date_field, *spec["extra"],
	])
	rows = frappe.get_all(
		spec["doctype"],
		filters={"docstatus": 1, "status": PENDING},
		fields=list(dict.fromkeys(fields)),
		order_by="modified desc",
		limit_page_length=0,
	)

	out = []
	for row in rows:
		waiting, level = _charge_waiting_for(row["name"])
		out.append(_card(spec, row, level, waiting, user, date_field))
	return out


def _charge_waiting_for(name):
	"""Whoever the first still-pending line is waiting on, and at which level."""
	lines = frappe.get_all(
		"Internal Charge Line",
		filters={"parent": name, "parenttype": INTERNAL_CHARGE},
		fields=["route", "current_level", "line_status"],
		order_by="idx",
		limit_page_length=0,
	)
	for line in lines:
		if (line.get("line_status") or "") != "Pending":
			continue
		try:
			route = {int(k): v for k, v in json.loads(line.get("route") or "{}").items()}
		except (ValueError, TypeError):
			route = {}
		level = int(line.get("current_level") or 0)
		if route.get(level):
			return route[level], level
	return None, 0


def _card(spec, row, level, waiting, user, date_field):
	amount = flt(row.get(spec["amount"])) if spec["amount"] else None
	extras = []
	for field in spec["extra"]:
		value = row.get(field)
		if value:
			extras.append({"label": _label_of(spec["doctype"], field), "value": value})
	requester = row.get("requested_by") or row.get("owner")
	return {
		"doctype": spec["doctype"],
		"label": _(spec["label"]),
		"name": row["name"],
		"title": row.get("title") or None,
		"level": level,
		"amount": amount,
		"currency": row.get("currency") or frappe.defaults.get_global_default("currency"),
		"date": row.get(date_field) if date_field else None,
		"party": row.get(spec["party"]) if spec["party"] else None,
		"party_label": spec["party_label"],
		"cost_center": row.get("cost_center"),
		"requested_by": requester,
		"requested_by_name": get_fullname(requester) if requester else None,
		"waiting_for": waiting,
		"waiting_for_name": get_fullname(waiting) if waiting else None,
		"is_mine": bool(waiting) and waiting == user,
		"extras": extras,
	}


def _label_of(doctype, fieldname):
	field = frappe.get_meta(doctype).get_field(fieldname)
	return _(field.label) if field and field.label else fieldname


@frappe.whitelist()
def get_overview(scope: str = "mine") -> dict:
	"""Every pending document the user may read, grouped by kind.

	`scope` only filters what is shown: "mine" are the ones waiting on this user right now, "all"
	the rest as well, so a manager can see where a request is stuck without being able to act on it.
	"""
	user = frappe.session.user
	queues, items = [], []

	for spec in _readable_queues():
		try:
			rows = _rows_for(spec, user)
		except Exception:
			# one broken doctype must not blank the whole page
			frappe.log_error(
				title="Approval Center: {0} failed".format(spec["doctype"]),
				message=frappe.get_traceback(),
			)
			continue

		mine = [row for row in rows if row["is_mine"]]
		shown = mine if scope == "mine" else rows
		queues.append({
			"doctype": spec["doctype"],
			"label": _(spec["label"]),
			"icon": spec["icon"],
			"count": len(shown),
			"mine": len(mine),
			"total": len(rows),
		})
		items.extend(shown)

	# mine first, then oldest first -- what has waited longest is what needs deciding
	items.sort(key=lambda row: (not row["is_mine"], str(row["date"] or ""), row["name"]))
	return {
		"scope": scope,
		"user": user,
		"queues": queues,
		"items": items,
		"total": len(items),
		"mine": sum(1 for row in items if row["is_mine"]),
	}


# --------------------------------------------------------------------------- acting


@frappe.whitelist()
def act(doctype: str, name: str, action: str, reason: str | None = None) -> dict:
	"""Approve or reject, through the document's own method.

	Deliberately thin: every check that matters -- is it still pending, is it this user's level --
	lives in `approval.check_approver()`, which those methods call. Repeating them here would create
	a second opinion that could disagree with the first.
	"""
	if action not in ("approve", "reject"):
		frappe.throw(_("Unknown action {0}.").format(action))
	if action == "reject" and not (reason or "").strip():
		frappe.throw(_("Give the reason of the rejection."))

	if doctype in PURCHASES:
		from imogi_finance import purchase_approval

		if action == "approve":
			purchase_approval.approve(doctype, name)
		else:
			purchase_approval.reject(doctype, name, reason)
	elif doctype == "Journal Entry":
		from imogi_finance import bank_entry_approval

		if action == "approve":
			bank_entry_approval.approve(name)
		else:
			bank_entry_approval.reject(name, reason)
	else:
		doc = frappe.get_doc(doctype, name)
		if action == "approve":
			doc.approve()
		else:
			doc.reject(reason)

	status = frappe.db.get_value(doctype, name, _status_field(doctype))
	return {"doctype": doctype, "name": name, "status": status}
