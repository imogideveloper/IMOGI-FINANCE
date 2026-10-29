"""Approval Inbox (page approval-inbox): the user's own queue of documents waiting for their approval, a summary of
the one chosen (what is asked, its lines, its budget, its attachments, its approval so far) and approving or
rejecting it, one by one or several at once. The queue is Outstanding Approvals' (every kind on the approval engine,
Internal Charge lines and HRMS's Expense Claims); the actions are each document's own (the same rules as its form)."""

import frappe
from frappe import _
from frappe.utils import (
	add_days,
	flt,
	get_datetime,
	get_first_day,
	get_fullname,
	get_quarter_start,
	get_year_start,
	getdate,
	strip_html,
)

from imogi_finance import approval, budget_control, purchase_approval
from imogi_finance.approval import LEVELS
from imogi_finance.imogi_finance.report.outstanding_approvals import outstanding_approvals as queue

CLAIM = "Expense Claim"
CHARGE = "Internal Charge"
# the document's lines shown in its summary
TABLES = {
	"Expense Request": "items",
	"Administrative Payment Voucher": "items",
	"Transfer Application": "items",
	CHARGE: "lines",
	"Request for Quotation": "items",
	"Purchase Order": "items",
	CLAIM: "expenses",
}
# each line as the inbox shows it: its name, what is under it, its quantity, its amount
LINES = {
	"Expense Request": {"title": "description", "sub": ("expense_account",), "amount": ("net_amount", "amount")},
	"Administrative Payment Voucher": {"title": "description", "sub": ("account",), "amount": ("amount",)},
	"Transfer Application": {"title": "party_name", "sub": ("description", "bank", "account_no"), "amount": ("amount",)},
	CHARGE: {"title": "target_cost_center", "sub": ("expense_account", "line_status"), "amount": ("amount",)},
	"Request for Quotation": {"title": "item_name", "sub": ("item_code", "item_group"), "qty": True, "rate": "expected_rate"},
	"Purchase Order": {"title": "item_name", "sub": ("item_code", "item_group"), "qty": True, "amount": ("amount",)},
	CLAIM: {"title": "expense_type", "sub": ("expense_date", "description"), "amount": ("sanctioned_amount", "amount")},
}
# the document's facts (label, field; "@user" a user's full name, "@cc" a cost center's short name)
FACTS = {
	"Purchase Order": [("Supplier", "supplier_name"), ("Tanggal Pesan", "transaction_date"), ("Diajukan oleh", "owner@user"),
		("Estimasi Tiba", "schedule_date"), ("Cabang Tujuan", "@purchase_cc")],
	"Request for Quotation": [("Vendor", "purchase_vendor"), ("Tanggal", "transaction_date"), ("Diajukan oleh", "owner@user"),
		("Dibutuhkan", "schedule_date"), ("Cabang", "@purchase_cc")],
	"Expense Request": [("Supplier", "supplier_name"), ("Tanggal", "request_date"), ("Diajukan oleh", "requested_by@user"),
		("Cabang", "cost_center@cc"), ("No. Invoice Supplier", "supplier_invoice_no")],
	"Administrative Payment Voucher": [("Tanggal", "posting_date"), ("Diajukan oleh", "requested_by@user"), ("Cabang", "cost_center@cc")],
	"Additional Budget Request": [("Tanggal", "posting_date"), ("Diajukan oleh", "requested_by@user"), ("Cabang", "cost_center@cc"),
		("Anggaran", "budget_reason")],
	"Budget Reclass Request": [("Tanggal", "posting_date"), ("Diajukan oleh", "requested_by@user"), ("Cabang", "cost_center@cc"),
		("Anggaran", "budget_reason")],
	"Transfer Application": [("Tanggal", "posting_date"), ("Tanggal Transfer", "transfer_date"), ("Diajukan oleh", "requested_by@user"),
		("Cabang", "cost_center@cc")],
	CHARGE: [("Tanggal", "posting_date"), ("Diajukan oleh", "requested_by@user"), ("Dari Cabang", "source_cost_center@cc")],
	CLAIM: [("Karyawan", "employee_name"), ("Tanggal", "posting_date"), ("Cabang", "cost_center@cc")],
}
# the document's own words (why it is asked)
TEXTS = ("reason", "justification", "description", "purpose", "remarks", "remark", "notes")
# the kinds whose lines go against a budget (budget_control)
BUDGETED = ("Expense Request", "Administrative Payment Voucher", "Purchase Order")
MAX_LINES = 30
MAX_HISTORY = 200


@frappe.whitelist()
def get_queue() -> list:
	"""The documents waiting for the user's approval, the longest waiting first."""
	return queue.data(frappe._dict(approver=frappe.session.user))


@frappe.whitelist()
def get_count() -> int:
	return len(get_queue())


@frappe.whitelist()
def get_inbox(period: str = "month") -> dict:
	"""The inbox: what waits for the user (whenever it came) and what they approved / rejected in the period, each with
	its approval so far (who, level by level) and how many lines it has."""
	pending = [{**row, "state": "waiting"} for row in get_queue()]
	done = history(*period_range(period))
	for row in pending + done:
		row.update(outline(row["document_type"], row["document"]))
		row["cost_center_short"] = budget_control.short(row.get("cost_center"))
	return {"pending": pending, "done": done, "user": frappe.session.user}


def period_range(period):
	day = getdate()
	start = {
		"today": day,
		"week": add_days(day, -day.weekday()),
		"month": get_first_day(day),
		"quarter": get_quarter_start(day),
		"year": get_year_start(day),
	}.get(period, get_first_day(day))
	return get_datetime(start), get_datetime(add_days(day, 1))


def history(start, end):
	"""The documents the user approved (a level of theirs) or rejected between start and end, the latest first."""
	user = frappe.session.user
	acted = {}  # (doctype, name): (state, when)
	for doctype in queue.KINDS:
		meta = frappe.get_meta(doctype)
		if not meta.has_field("rejected_by"):
			continue
		for level in LEVELS:
			for name, when in frappe.get_all(doctype, {f"level_{level}_user": user, f"level_{level}_approved_on": ["between", [start, end]]},
					["name", f"level_{level}_approved_on"], as_list=True):
				acted[(doctype, name)] = ("approved", when)
		for name, when in frappe.get_all(doctype, {"rejected_by": user, "rejected_on": ["between", [start, end]]}, ["name", "rejected_on"], as_list=True):
			acted[(doctype, name)] = ("rejected", when)
	for name, when in frappe.get_all("Internal Charge Line", {"approver": user, "line_status": "Approved", "approved_on": ["between", [start, end]]},
			["parent", "approved_on"], as_list=True):
		acted[(CHARGE, name)] = ("approved", when)
	for name, when in frappe.get_all(CHARGE, {"rejected_by": user, "rejected_on": ["between", [start, end]]}, ["name", "rejected_on"], as_list=True):
		acted[(CHARGE, name)] = ("rejected", when)
	if frappe.db.exists("DocType", CLAIM):
		# (a claim is approved / rejected as it is submitted: when it was submitted, not when it was last changed (paid))
		for name, status, modified in frappe.get_all(CLAIM, {"expense_approver": user, "docstatus": 1, "approval_status": ["in", ["Approved", "Rejected"]],
				"modified": [">=", start]}, ["name", "approval_status", "modified"], as_list=True):
			when = submitted_on(CLAIM, name) or modified
			if start <= get_datetime(when) < end:
				acted[(CLAIM, name)] = (status.lower(), when)
	rows = []
	for (doctype, name), (state, when) in sorted(acted.items(), key=lambda item: item[1][1], reverse=True)[:MAX_HISTORY]:
		row = row_of(doctype, name)
		if row:
			rows.append({**row, "state": state, "acted_on": when})
	return rows


def submitted_on(doctype, name):
	return frappe.db.get_value(
		"Version", {"ref_doctype": doctype, "docname": name, "data": ["like", '%["docstatus", 0, 1]%']}, "creation", order_by="creation asc"
	)


def row_of(doctype, name):
	"""A document as a queue row (outstanding_approvals' shape) when it no longer waits for the user."""
	doc = frappe.get_doc(doctype, name)
	if not doc.has_permission("read"):
		return None
	conf = queue.KINDS.get(doctype, {})
	if doctype == CLAIM:
		conf = {"amount": "total_claimed_amount", "title": "remark", "by": "owner", "cost_center": "cost_center"}
		title = ", ".join(dict.fromkeys(_(line.expense_type) for line in doc.expenses))
	elif doctype == CHARGE:
		conf = {"title": "reason", "by": "requested_by", "cost_center": "source_cost_center"}
		title = doc.reason
	else:
		title = doc.get(conf.get("title") or "") or doc.get(conf.get("details") or "")
	if doctype == "Request for Quotation" and title:
		title = frappe.get_cached_value("Supplier", title, "supplier_name") or title
	by = doc.get(conf.get("by") or "owner")
	cost_center = doc.get(conf.get("cost_center") or "")
	if doctype in purchase_approval.DOCTYPES and not cost_center:
		cost_center = purchase_approval.cost_center_of(doc)
	return {
		"document_type": doctype,
		"document": name,
		"title": title,
		"requested_by": by,
		"requested_by_name": doc.get("employee_name") if doctype == CLAIM else (get_fullname(by) if by else ""),
		"cost_center": cost_center,
		# (an Internal Charge: the user's own lines, as in their queue)
		"amount": flt(doc.get(conf["amount"])) if conf.get("amount")
		else sum(flt(line.amount) for line in doc.get("lines") or [] if line.approver == frappe.session.user),
		"since": getdate(doc.creation),
	}


def outline(doctype, name):
	"""For a row: its approval level by level (who, and where it stands) and how many lines it has."""
	table = TABLES.get(doctype)
	count = 0
	if table:
		child = frappe.get_meta(doctype).get_field(table).options
		count = frappe.db.count(child, {"parent": name, "parenttype": doctype, "parentfield": table})
	if doctype in (CLAIM, CHARGE):
		the_steps = steps(frappe.get_doc(doctype, name))
	else:
		the_steps = quick_steps(doctype, name)
	return {
		"steps": [{"name": step.get("name"), "user": step.get("user"), "state": step.get("state")} for step in the_steps],
		"lines_count": count,
	}


def quick_steps(doctype, name):
	"""A row's approval from its level fields only (one query; approval.get_steps without the whole document)."""
	status_field = "status" if doctype in approval.OWN_STATUS else "approval_status"
	fields = ["current_level", "rejected_by", f"{status_field} as status"]
	fields += [f"level_{level}_{part}" for level in LEVELS for part in ("user", "approved_on")]
	doc = frappe.db.get_value(doctype, name, fields, as_dict=True)
	out = []
	for level in LEVELS:
		user = doc.get(f"level_{level}_user")
		if not user:
			continue
		if doc.get(f"level_{level}_approved_on"):
			state = "approved"
		elif doc.status == "Rejected" and doc.rejected_by == user:
			state = "rejected"
		elif doc.status == "Pending Approval" and doc.current_level == level:
			state = "waiting"
		else:
			state = "later" if doc.status == "Pending Approval" else "skipped"
		out.append({"level": level, "user": user, "name": get_fullname(user), "state": state})
	return out


@frappe.whitelist()
def get_preview(doctype: str, name: str) -> dict:
	"""What the approver needs to decide on a document without opening it."""
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("read")
	currency = doc.get("currency") or frappe.get_cached_value("Company", doc.get("company"), "default_currency")
	row = row_of(doctype, name) or {}
	the_steps = steps(doc)
	return {
		"doctype": doctype,
		"name": name,
		"label": _(doctype),
		"currency": currency,
		"title": row.get("title"),
		"amount": row.get("amount"),
		"status": status_of(doc),
		"mine": waiting_for_me(doc, the_steps),
		"facts": facts(doc),
		"texts": [
			{"label": _(doc.meta.get_label(field)), "text": doc.get(field)}
			for field in TEXTS
			if doc.meta.has_field(field) and (doc.get(field) or "").strip()
		],
		"attachments": frappe.get_all(
			"File",
			filters={"attached_to_doctype": doctype, "attached_to_name": name},
			fields=["file_name", "file_url"],
			order_by="creation",
		),
		"lines": lines(doc),
		"steps": the_steps,
		"can_print": frappe.has_permission(doctype, "print", doc),
		"document": document(doc),
	}


# The whole document (a Purchase Order, an Expense Request) as the inbox draws it: its sections of fields, its lines,
# its taxes, its totals, then the rest (other information, payment terms, addresses, terms). Each field (label, field)
# or (label, field, kind): kind "user" a user's full name, "cc" / "account" a short name, "check" yes / no, "money";
# a section shows its filled fields only (a check always where "always" is given).
DOCUMENTS = {
	"Purchase Order": {
		"head": [
			("Detail", [("Vendor", "supplier_name"), ("Purchase Type", "purchase_type"), ("Tanggal Order", "transaction_date"),
				("Dibutuhkan", "schedule_date"), ("Cabang", "operating_unit"), ("Cost Center", "@purchase_cc"),
				("Vendor Reference", "vendor_reference"), ("Request for Quotation", "request_for_quotation"), ("Gudang", "set_warehouse", "cc"),
				("Dibuat oleh", "owner", "user")]),
			("Penilaian & Serah Terima", [("Appraiser", "appraiser"), ("TNT", "tnt"), ("Rencana Serah Terima Unit", "planned_unit_handover"),
				("Rencana Serah Terima SSK", "planned_ssk_handover"), ("STNK Atas Nama", "stnk_owner")]),
			("Penjual", [("Nama Penjual", "seller_name"), ("KTP Penjual", "seller_id_no"), ("Nomor HP", "seller_phone"), ("Alamat", "seller_address")]),
		],
		"lines": ("items", [("Item", "item_name", "title"), ("Kode", "item_code", "sub"), ("Grup", "item_group", "sub"), ("Qty", "qty", "qty"),
			("Satuan", "uom", "unit"), ("Harga", "rate", "money"), ("Disc.", "discount_amount", "discount"), ("Jumlah", "amount", "money")]),
		"taxes": ("taxes", "description", "rate", "tax_amount"),
		"totals": [("Total", "total"), ("Diskon", "discount_amount", "minus"), ("Pajak", "total_taxes_and_charges"), ("Grand Total", "grand_total", "grand")],
		"tail": [
			("Informasi Lainnya", [("Scheduled Date", "scheduled_date"), ("Deliver To", "deliver_to"), ("Already Receipt", "already_receipt", "check"),
				("Receipt Date", "receipt_date"), ("PO Already Valid", "po_already_valid", "check"), ("Valid Date", "valid_date"),
				("Payment Date", "payment_date"), ("Purchase Rep.", "purchase_representative", "user"),
				("Purchase Team", "purchase_team"), ("Payment Terms", "payment_terms_template")]),
			("Alamat", [("Alamat Vendor", "address_display", "address"), ("Alamat Pengiriman", "shipping_address_display", "address")]),
			("Syarat & Ketentuan", [("Syarat", "terms", "text")]),
		],
		"schedule": ("payment_schedule", "due_date", "invoice_portion", "payment_amount"),
	},
	"Expense Request": {
		"head": [
			("Detail", [("Supplier", "supplier_name"), ("NPWP Supplier", "supplier_tax_id"), ("No. Invoice Supplier", "supplier_invoice_no"),
				("Tgl Invoice Supplier", "supplier_invoice_date"), ("Tgl Request", "request_date"), ("Diajukan oleh", "requested_by", "user"),
				("Cost Center", "cost_center", "cc")]),
			("Pajak", [("PPN", "ppn_template"), ("No. Faktur Pajak", "tax_invoice"), ("Tgl Faktur Pajak", "tax_invoice_date"),
				("DPP PPh", "pph_base", "money")]),
		],
		"lines": ("items", [("Deskripsi", "description", "title"), ("Akun", "expense_account", "sub"), ("Cost Center", "cost_center", "sub"),
			("Jumlah", "amount", "money")]),
		"totals": [("Total (DPP)", "total"), ("PPN", "total_ppn"), ("PPh", "total_pph", "minus"), ("Pembulatan PPN", "ppn_rounding"),
			("Grand Total", "grand_total", "grand")],
		"tail": [
			("Biaya Dibayar di Muka", [("Mulai", "deferred_start_date"), ("Jumlah Bulan", "deferred_periods")]),
			("Purchase Invoice", [("Purchase Invoice", "purchase_invoice")]),
		],
	},
}


def document(doc):
	layout = DOCUMENTS.get(doc.doctype)
	if not layout:
		return None
	out = {
		"head": sections(doc, layout["head"]),
		"tail": sections(doc, layout.get("tail", [])),
		"totals": [
			{"label": label, "value": flt(doc.get(field)), "kind": (rest or [None])[0]}
			for label, field, *rest in layout["totals"]
			if flt(doc.get(field)) or (rest and rest[0] == "grand")
		],
	}
	table, columns = layout["lines"]
	rows = doc.get(table) or []
	shown = [
		{"label": label, "kind": kind}
		for label, field, kind in columns
		if kind not in ("discount", "flag") or any(flt(row.get(field)) for row in rows)
	]
	out["lines"] = {
		"columns": shown,
		"rows": [
			[cell(row, field, kind) for label, field, kind in columns if any(c["label"] == label for c in shown)]
			for row in rows
		],
	}
	if layout.get("taxes"):
		table, description, rate, amount = layout["taxes"]
		out["taxes"] = [
			{"label": row.get(description), "rate": flt(row.get(rate)), "amount": flt(row.get(amount))} for row in doc.get(table) or []
		]
	if layout.get("schedule"):
		table, due, portion, amount = layout["schedule"]
		out["schedule"] = [
			{"due": str(getdate(row.get(due))) if row.get(due) else "", "portion": flt(row.get(portion)), "amount": flt(row.get(amount))}
			for row in doc.get(table) or []
		]
	return out


def sections(doc, layout):
	out = []
	for title, fields in layout:
		values = []
		for label, field, *rest in fields:
			kind = rest[0] if rest else None
			value = field_value(doc, field, kind)
			if value not in (None, "") or kind == "check":
				values.append({"label": label, "value": value, "kind": kind})
		# (a section of switches only, all off: not shown)
		if any(v["kind"] != "check" or v["value"] for v in values):
			out.append({"title": title, "fields": values})
	return out


def field_value(doc, field, kind=None):
	if field == "@purchase_cc":
		return budget_control.short(purchase_approval.cost_center_of(doc))
	value = doc.get(field)
	df = doc.meta.get_field(field)
	if kind == "check":
		return bool(value)
	if not value:
		return None
	if kind == "user":
		return get_fullname(value)
	if kind in ("cc", "account"):
		return budget_control.short(value)
	if kind == "money":
		return flt(value)
	if kind == "percent":
		return f"{flt(value):g}%"
	if kind in ("address", "text"):
		text = strip_html(str(value).replace("<br>", "\n"))
		return "\n".join(line.strip() for line in text.splitlines() if line.strip())
	if df and df.fieldtype == "Date":
		return str(getdate(value))
	if df and df.fieldtype == "Datetime":
		return str(value)[:16]
	if df and df.fieldtype == "Link" and df.options in ("Account", "Cost Center", "Warehouse"):
		return budget_control.short(value)
	if df and df.fieldtype == "Link" and df.options == "Employee":
		return frappe.db.get_value("Employee", value, "employee_name") or value
	return value


def cell(row, field, kind):
	value = row.get(field)
	if kind in ("money", "qty", "discount"):
		return flt(value)
	if kind == "flag":
		return bool(value)
	df = row.meta.get_field(field)
	if df and df.fieldtype == "Link" and df.options in ("Account", "Cost Center"):
		return budget_control.short(value)
	return value or ""


def status_of(doc):
	"""Waiting / approved / rejected (or the document's own status otherwise)."""
	if doc.doctype == CLAIM:
		value = doc.approval_status if doc.docstatus == 1 else "Pending Approval" if doc.approval_status == "Draft" else doc.approval_status
	elif doc.doctype == CHARGE:
		value = doc.status
	else:
		value = doc.get(approval.status_field(doc))
	return {"Pending Approval": "waiting", "Approved": "approved", "Rejected": "rejected"}.get(value, value)


def waiting_for_me(doc, the_steps):
	if doc.doctype == CLAIM:
		return doc.docstatus == 0 and doc.approval_status == "Draft" and doc.expense_approver == frappe.session.user
	return any(step.get("state") == "waiting" and step.get("user") == frappe.session.user for step in the_steps)


def facts(doc):
	out = []
	for label, spec in FACTS.get(doc.doctype, []):
		field, _sep, kind = spec.partition("@")
		if spec == "@purchase_cc":
			value = budget_control.short(purchase_approval.cost_center_of(doc))
		else:
			value = doc.get(field)
			if kind == "user" and value:
				value = get_fullname(value)
			elif kind == "cc":
				value = budget_control.short(value)
			elif doc.meta.get_field(field) and doc.meta.get_field(field).fieldtype == "Date" and value:
				value = str(getdate(value))
		if value:
			out.append({"label": label, "value": value})
	return out


def lines(doc):
	"""The document's lines, each with its name, what is under it (code, group...), quantity and amount."""
	table = TABLES.get(doc.doctype)
	shape = LINES.get(doc.doctype)
	if not table or not shape or not doc.meta.has_field(table):
		return None
	rows = []
	for row in doc.get(table)[:MAX_LINES]:
		sub = [text(row, field) for field in shape["sub"]]
		amount = flt(row.qty) * flt(row.get(shape["rate"])) if shape.get("rate") else next(
			(flt(row.get(field)) for field in shape["amount"] if flt(row.get(field))), 0
		)
		rows.append(
			{
				"title": text(row, shape["title"]) or row.get("item_code") or _("Line {0}").format(row.idx),
				"sub": [value for value in sub if value],
				"qty": flt(row.qty) if shape.get("qty") else None,
				"uom": row.get("uom") if shape.get("qty") else None,
				"amount": amount,
			}
		)
	return {"rows": rows, "count": len(doc.get(table)), "more": max(len(doc.get(table)) - MAX_LINES, 0)}


def text(row, field):
	value = row.get(field)
	if not value:
		return ""
	df = row.meta.get_field(field)
	if df and df.fieldtype == "Link" and df.options in ("Account", "Cost Center"):
		return budget_control.short(value)
	if df and df.fieldtype in ("Text Editor", "Small Text", "Text"):
		return strip_html(value).strip()[:120]
	if df and df.fieldtype == "Date":
		return str(getdate(value))
	return str(value)


def budget(doc):
	"""Each budget the document goes against: its remaining before and after this document (none without)."""
	if doc.doctype not in BUDGETED:
		return []
	try:
		rows = [row for row in budget_control.status(doc) if row.get("budget")]
	except Exception:
		return []
	return [
		{
			"account": budget_control.short(row["account"]),
			"cost_center": budget_control.short(row["budget_cost_center"]),
			"before": row["remaining"] + row["this"],
			"after": row["remaining"],
			"over": row["over"],
		}
		for row in rows
	]


def steps(doc):
	if doc.doctype == CLAIM:
		state = {"Approved": "approved", "Rejected": "rejected"}.get(doc.approval_status, "waiting")
		return [{"level": 1, "user": doc.expense_approver, "name": get_fullname(doc.expense_approver), "state": state}]
	try:
		return approval.get_steps(doc.doctype, doc.name)
	except Exception:
		return []


@frappe.whitelist()
def act(doctype: str, name: str, action: str, reason: str | None = None) -> dict:
	"""The user approves (with a note, if any) / rejects (with the reason) one document, as its form would."""
	if action not in ("approve", "reject"):
		frappe.throw(_("Unknown action {0}.").format(action))
	if action == "reject" and not (reason or "").strip():
		frappe.throw(_("Give the reason of the rejection."))
	if doctype in purchase_approval.DOCTYPES:
		(purchase_approval.approve(doctype, name) if action == "approve" else purchase_approval.reject(doctype, name, reason))
	elif doctype == CLAIM:
		claim(name, action, reason)
	else:
		doc = frappe.get_doc(doctype, name)
		if not hasattr(doc, action):
			frappe.throw(_("{0} has no approval.").format(_(doctype)))
		doc.approve() if action == "approve" else doc.reject(reason)
	if action == "approve" and (reason or "").strip():
		frappe.get_doc(doctype, name).add_comment("Comment", _("Approval note: {0}").format(reason.strip()))
	return {"doctype": doctype, "name": name, "action": action}


def claim(name, action, reason):
	"""HRMS's Expense Claim: its approver sets it Approved / Rejected and submits it."""
	doc = frappe.get_doc(CLAIM, name)
	if doc.expense_approver != frappe.session.user:
		frappe.throw(_("{0} is approved by {1}.").format(name, frappe.bold(doc.expense_approver)), frappe.PermissionError)
	doc.approval_status = "Approved" if action == "approve" else "Rejected"
	if reason and action == "reject":
		doc.add_comment("Comment", _("Rejected: {0}").format(reason.strip()))
	doc.submit()


@frappe.whitelist()
def act_many(documents: str | list, action: str = "approve") -> list:
	"""Several approved at once (checked in the inbox): each on its own, one failing not stopping the others."""
	if action != "approve":
		frappe.throw(_("Several at once can only be approved; reject them one by one, each with its reason."))
	results = []
	for item in frappe.parse_json(documents) or []:
		try:
			act(item["doctype"], item["name"], "approve")
			frappe.db.commit()
			results.append({**item, "ok": True})
		except Exception as e:
			frappe.db.rollback()
			results.append({**item, "ok": False, "error": frappe.utils.strip_html(str(e))[:300]})
		frappe.clear_messages()
	return results
