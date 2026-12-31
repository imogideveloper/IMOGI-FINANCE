# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""Outstanding Approvals: the documents waiting for an approver (every kind on the approval engine, approval.py,
and HRMS's Expense Claims),
each with its level, amount and how long it has waited (since it was asked of the approver now: the open
assignment). An approver sees their own; an accounts / system manager any approver's, or all of them."""

import frappe
from frappe import _
from frappe.utils import date_diff, flt, fmt_money, get_fullname, getdate, today

from imogi_finance import purchase_approval
from imogi_finance.approval import LEVELS, OWN_STATUS

# each kind: its status field, its amount, its description, its requester, its cost center
KINDS = {
	"Expense Request": {"amount": "grand_total", "title": "supplier_name", "by": "requested_by", "cost_center": "cost_center"},
	"Administrative Payment Voucher": {"amount": "total", "title": "reason", "by": "requested_by", "cost_center": "cost_center"},
	"Additional Budget Request": {"amount": "amount", "title": "budget_reason", "details": "reason", "by": "requested_by", "cost_center": "cost_center"},
	"Budget Reclass Request": {"amount": "amount", "title": "budget_reason", "details": "reason", "by": "requested_by", "cost_center": "cost_center"},
	# (Auto Trust's purchase request: its vendor; its cost center its lines', as its approval takes it)
	"Request for Quotation": {"amount": "grand_total", "title": "purchase_vendor", "by": "owner", "cost_center": None},
	"Purchase Order": {"amount": "grand_total", "title": "supplier_name", "by": "owner", "cost_center": "cost_center"},
	"Transfer Application": {"amount": "total", "title": "purpose", "by": "requested_by", "cost_center": "cost_center"},
	"Accrual Release Request": {"amount": "release_amount", "title": "reason", "details": "explanation", "by": "requested_by", "cost_center": "cost_center"},
	"CG Clearing": {"amount": "clearing_amount", "title": "clearing_type", "details": "reason", "by": "owner", "cost_center": "cost_center"},
}
MANAGERS = ("Accounts Manager", "System Manager")
ALL = "All Approvers"


def execute(filters=None):
	filters = frappe._dict(filters or {})
	manager = bool(set(MANAGERS) & set(frappe.get_roles()))
	# (an approver sees their own queue only)
	if not manager or not filters.approver:
		filters.approver = frappe.session.user if not manager or filters.approver != ALL else ALL
	rows = data(filters)
	every = filters.approver == ALL
	return columns(every), rows, None, None, summary(rows)


def data(filters):
	rows = []
	for doctype, conf in KINDS.items():
		if filters.document_type and filters.document_type != doctype:
			continue
		meta = frappe.get_meta(doctype)
		status = "status" if doctype in OWN_STATUS else "approval_status"
		if not meta.has_field(status):
			continue
		fields = ["name", "current_level", "creation", conf["by"] + " as requested_by"]
		fields += [f"level_{level}_user" for level in LEVELS]
		for key in ("amount", "title", "details", "cost_center"):
			if conf.get(key) and meta.has_field(conf[key]):
				fields.append(f"{conf[key]} as {key}")
		for doc in frappe.get_all(doctype, {"docstatus": 1, status: "Pending Approval"}, fields):
			approver = doc.get(f"level_{doc.current_level}_user")
			if not approver or (filters.approver != ALL and approver != filters.approver):
				continue
			asked = frappe.db.get_value(
				"ToDo",
				{"reference_type": doctype, "reference_name": doc.name, "allocated_to": approver, "status": "Open"},
				"creation",
			)
			since = getdate(asked or doc.creation)
			days = date_diff(today(), since)
			if filters.older_than and days <= int(filters.older_than):
				continue
			if doctype in purchase_approval.DOCTYPES and not doc.get("cost_center"):
				doc.cost_center = purchase_approval.cost_center_of(frappe.get_doc(doctype, doc.name))
			if doctype == "Request for Quotation" and doc.get("title"):
				doc.title = frappe.get_cached_value("Supplier", doc.title, "supplier_name") or doc.title
			levels = [level for level in LEVELS if doc.get(f"level_{level}_user")]
			rows.append(
				{
					"document_type": doctype,
					"document": doc.name,
					# (a budget request's reason from the list; its own words, if it has no reason yet, and on hover)
					"title": doc.get("title") or doc.get("details"),
					"details": doc.get("details"),
					"requested_by": doc.requested_by,
					"requested_by_name": get_fullname(doc.requested_by) if doc.requested_by else "",
					"cost_center": doc.get("cost_center"),
					"level": f"{levels.index(doc.current_level) + 1}/{len(levels)}" if doc.current_level in levels else "",
					"amount": flt(doc.get("amount")),
					"since": since,
					"days": days,
					"approver": approver,
					"approver_name": get_fullname(approver),
				}
			)
	if not filters.document_type or filters.document_type == CLAIM:
		rows += claims(filters)
	if not filters.document_type or filters.document_type == CHARGE:
		rows += charges(filters)
	return sorted(rows, key=lambda row: -row["days"])


# an Internal Charge: approved line by line, each by the approvers of the cost center it charges (its own engine)
CHARGE = "Internal Charge"


def charges(filters):
	"""Each approver's lines of an Internal Charge waiting for them: one row (their lines' cost centers and amount)."""
	rows = []
	for doc in frappe.get_all(CHARGE, {"docstatus": 1, "status": "Pending Approval"}, ["name", "reason", "requested_by", "creation", "source_cost_center"]):
		waiting = {}
		# (its lines all: each one's place among them, "Line 2/3", the rows of one charge told apart)
		every_line = frappe.get_all("Internal Charge Line", {"parent": doc.name}, ["idx", "approver", "target_cost_center", "amount", "line_status"], order_by="idx")
		for line in every_line:
			if line.line_status == "Pending":
				waiting.setdefault(line.approver, []).append(line)
		for approver, lines in waiting.items():
			if not approver or (filters.approver != ALL and approver != filters.approver):
				continue
			asked = frappe.db.get_value("ToDo", {"reference_type": CHARGE, "reference_name": doc.name, "allocated_to": approver, "status": "Open"}, "creation")
			since = getdate(asked or doc.creation)
			days = date_diff(today(), since)
			if filters.older_than and days <= int(filters.older_than):
				continue
			rows.append(
				{
					"document_type": CHARGE,
					"document": doc.name,
					"title": doc.reason,
					"details": _("From {0}").format(doc.source_cost_center),
					"requested_by": doc.requested_by,
					"requested_by_name": get_fullname(doc.requested_by) if doc.requested_by else "",
					"cost_center": lines[0].target_cost_center if len(lines) == 1 else _("{0} cost centers").format(len(lines)),
					"level": _("Line {0}/{1}").format(lines[0].idx, len(every_line)) if len(lines) == 1 else _("{0} of {1} lines").format(len(lines), len(every_line)),
					"amount": sum(flt(line.amount) for line in lines),
					"since": since,
					"days": days,
					"approver": approver,
					"approver_name": get_fullname(approver),
				}
			)
	return rows


# HRMS's Expense Claim: its own approval (a draft waiting for its expense approver), not the engine's
CLAIM = "Expense Claim"


def claims(filters):
	"""Expense Claims waiting for their approver: their kinds of expense as the subject (short, from a list), the
	employee as the requester, one level; waiting since they were made."""
	if not frappe.db.exists("DocType", CLAIM):
		return []
	rows = []
	conditions = {"docstatus": 0, "approval_status": "Draft", "expense_approver": ["is", "set"]}
	if filters.approver != ALL:
		conditions["expense_approver"] = filters.approver
	for doc in frappe.get_all(CLAIM, conditions, ["name", "employee", "employee_name", "expense_approver", "cost_center", "total_claimed_amount", "creation", "remark"]):
		since = getdate(doc.creation)
		days = date_diff(today(), since)
		if filters.older_than and days <= int(filters.older_than):
			continue
		kinds = frappe.get_all("Expense Claim Detail", {"parent": doc.name}, pluck="expense_type", order_by="idx")
		user = frappe.db.get_value("Employee", doc.employee, "user_id")
		rows.append(
			{
				"document_type": CLAIM,
				"document": doc.name,
				"title": ", ".join(dict.fromkeys(_(kind) for kind in kinds)),
				"details": doc.remark,
				"requested_by": user or doc.employee,
				"requested_by_name": doc.employee_name,
				"cost_center": doc.cost_center,
				"level": "1/1",
				"amount": flt(doc.total_claimed_amount),
				"since": since,
				"days": days,
				"approver": doc.expense_approver,
				"approver_name": get_fullname(doc.expense_approver),
			}
		)
	return rows


def columns(every):
	# (the requester for one's own queue, the approver for all of them, both on a wide screen: shown or not by the
	# report's script, as wide as the screen is; the other on hover)
	return [
		{"label": _("Document"), "fieldname": "document", "fieldtype": "Dynamic Link", "options": "document_type", "width": 138},
		{"label": _("Type"), "fieldname": "document_type", "fieldtype": "Data", "width": 100},
		{"label": _("Subject"), "fieldname": "title", "fieldtype": "Data", "width": 182},
		{"label": _("Cost Center"), "fieldname": "cost_center", "fieldtype": "Link", "options": "Cost Center", "width": 136},
		{"label": _("Level"), "fieldname": "level", "fieldtype": "Data", "width": 58},
		{"label": _("Amount"), "fieldname": "amount", "fieldtype": "Currency", "width": 118},
		{"label": _("Waiting"), "fieldname": "days", "fieldtype": "Int", "width": 74},
		{"label": _("Requested By"), "fieldname": "requested_by", "fieldtype": "Link", "options": "User", "width": 138},
		{"label": _("Approver"), "fieldname": "approver", "fieldtype": "Link", "options": "User", "width": 130},
		{"label": _("Since"), "fieldname": "since", "fieldtype": "Date", "hidden": 1},
	]


def summary(rows):
	"""Its cards: how many wait, their amount (whole rupiah, as the table), the oldest, the ones past a month."""
	oldest = max((row["days"] for row in rows), default=0)
	late = sum(1 for row in rows if row["days"] > 30)
	currency = frappe.get_cached_value("Company", frappe.defaults.get_user_default("Company"), "default_currency")
	return [
		{"value": len(rows), "label": _("Waiting"), "datatype": "Int", "indicator": "Blue"},
		{"value": fmt_money(sum(row["amount"] for row in rows), precision=0, currency=currency), "label": _("Amount"), "datatype": "Data"},
		{
			"value": "—" if not rows else _("1 day") if oldest == 1 else _("{0} days").format(oldest),
			"label": _("Oldest"),
			"datatype": "Data",
			"indicator": "Red" if oldest > 30 else "Orange" if oldest > 7 else "Green",
		},
		{"value": late, "label": _("Over 30 days"), "datatype": "Int", "indicator": "Red" if late else "Green"},
	]


@frappe.whitelist()
def get_approvers() -> list:
	"""For a manager's filter: the users with a document waiting for them, by name."""
	if not set(MANAGERS) & set(frappe.get_roles()):
		return [{"value": frappe.session.user, "label": get_fullname(frappe.session.user)}]
	users = set()
	for doctype in KINDS:
		status = "status" if doctype in OWN_STATUS else "approval_status"
		if not frappe.get_meta(doctype).has_field(status):
			continue
		for doc in frappe.get_all(doctype, {"docstatus": 1, status: "Pending Approval"}, ["current_level"] + [f"level_{level}_user" for level in LEVELS]):
			users.add(doc.get(f"level_{doc.current_level}_user"))
	if frappe.db.exists("DocType", CLAIM):
		users.update(frappe.get_all(CLAIM, {"docstatus": 0, "approval_status": "Draft", "expense_approver": ["is", "set"]}, pluck="expense_approver"))
	return [{"value": user, "label": get_fullname(user)} for user in sorted(filter(None, users))]
