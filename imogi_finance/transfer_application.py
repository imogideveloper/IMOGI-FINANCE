# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""Transfer Application: a request for finance to pay several beneficiaries by bank transfer — each line a party
and what it pays (a Purchase Invoice; an Expense Request, by its Purchase Invoice; a Purchase Order's down
payment; an Expense Claim; or nothing, an advance, as Transfer Application Settings allow), the bank account it
goes to (the party's: Supplier / Customer > Bank Details, Employee > bank) — approved level by level (Approval
Setting, its Transfer Application line), printed for the bank, then paid by one Payment Entry per beneficiary
(made here, checked and submitted by finance); it is Paid when they all are.
With the settings' Match Bank Transactions, a statement's withdrawal is reconciled at once with the one such
payment it equals; otherwise the Bank Reconciliation Tool does it."""

import json

import frappe
from frappe import _
from frappe.utils import add_days, flt, getdate, nowdate

SETTINGS = "Transfer Application Settings"
TRANSFER = "Transfer Application"
REFERENCES = {
	"Purchase Invoice": "allow_purchase_invoice",
	"Expense Request": "allow_expense_request",
	"Purchase Order": "allow_purchase_order",
	"Expense Claim": "allow_expense_claim",
}


def settings():
	return frappe.get_cached_doc(SETTINGS)


def allowed_references():
	conf = settings()
	return [doctype for doctype, field in REFERENCES.items() if conf.get(field)]


# ---- a line's details ----------------------------------------------------------------------------------------------
def bank_of(party_type, party):
	"""Where a party is paid: a supplier's / customer's Bank Details, an employee's bank and account."""
	if not party:
		return {}
	if party_type == "Employee":
		row = frappe.db.get_value("Employee", party, ["employee_name", "bank_name", "bank_ac_no"], as_dict=True) or {}
		return {"party_name": row.get("employee_name"), "bank": row.get("bank_name"), "account_no": row.get("bank_ac_no"), "account_holder": row.get("employee_name")}
	name_field = "supplier_name" if party_type == "Supplier" else "customer_name"
	fields = [name_field] + [f for f in ("bank", "bank_account_no", "bank_account_holder", "bank_branch") if frappe.get_meta(party_type).has_field(f)]
	row = frappe.db.get_value(party_type, party, fields, as_dict=True) or {}
	return {
		"party_name": row.get(name_field),
		"bank": row.get("bank"),
		"account_no": row.get("bank_account_no"),
		"account_holder": row.get("bank_account_holder") or row.get(name_field),
		"bank_branch": row.get("bank_branch"),
	}


def invoice_of_request(request):
	"""An Expense Request's Purchase Invoice with something to pay (it is paid by its invoice)."""
	return frappe.db.get_value("Purchase Invoice", {"expense_request": request, "docstatus": 1, "outstanding_amount": [">", 0]}, "name", order_by="posting_date")


def cost_center_of(doctype, name):
	from imogi_finance import approval

	header = frappe.get_meta(doctype).has_field("cost_center") and frappe.db.get_value(doctype, name, "cost_center")
	if header:
		return header
	child = {"Purchase Invoice": "Purchase Invoice Item", "Purchase Order": "Purchase Order Item", "Expense Claim": "Expense Claim Detail"}.get(doctype)
	return approval.common_cost_center(frappe.get_all(child, {"parent": name}, pluck="cost_center")) if child else None


@frappe.whitelist()
def reference_details(doctype: str, name: str) -> dict:
	"""A document a line pays: its party, what is still to pay on it, what it is for, its cost center, and the
	party's bank."""
	if doctype not in allowed_references():
		frappe.throw(_("A line cannot pay a {0} (Transfer Application Settings).").format(_(doctype)))
	frappe.has_permission(doctype, "read", name, throw=True)
	if doctype == "Expense Request":
		invoice = invoice_of_request(name)
		if not invoice:
			frappe.throw(_("{0} has no submitted Purchase Invoice to pay yet: make its invoice first.").format(frappe.bold(name)), title=_("No Invoice Yet"))
		details = reference_details("Purchase Invoice", invoice) if "Purchase Invoice" in allowed_references() else _invoice(invoice)
		return {**details, "description": _("{0} (invoice {1})").format(name, invoice)}
	if doctype == "Purchase Invoice":
		return _invoice(name)
	if doctype == "Purchase Order":
		po = frappe.db.get_value(doctype, name, ["supplier", "rounded_total", "grand_total", "advance_paid", "docstatus"], as_dict=True)
		_submitted(po, doctype, name)
		return _line("Supplier", po.supplier, max(0, flt(po.rounded_total or po.grand_total) - flt(po.advance_paid)), _("Down payment {0}").format(name), cost_center_of(doctype, name))
	claim = frappe.db.get_value(doctype, name, ["employee", "total_sanctioned_amount", "total_amount_reimbursed", "total_advance_amount", "docstatus", "remark"], as_dict=True)
	_submitted(claim, doctype, name)
	left = flt(claim.total_sanctioned_amount) - flt(claim.total_amount_reimbursed) - flt(claim.total_advance_amount)
	return _line("Employee", claim.employee, max(0, left), claim.remark or name, cost_center_of(doctype, name))


def _invoice(name):
	pi = frappe.db.get_value("Purchase Invoice", name, ["supplier", "outstanding_amount", "bill_no", "docstatus", "remarks"], as_dict=True)
	_submitted(pi, "Purchase Invoice", name)
	return _line("Supplier", pi.supplier, flt(pi.outstanding_amount), pi.bill_no or name, cost_center_of("Purchase Invoice", name))


def _submitted(row, doctype, name):
	if not row or row.docstatus != 1:
		frappe.throw(_("{0} is not a submitted {1}.").format(frappe.bold(name), _(doctype)))


def _line(party_type, party, amount, description, cost_center):
	return {"party_type": party_type, "party": party, "amount": amount, "description": description, "cost_center": cost_center, **bank_of(party_type, party)}


@frappe.whitelist()
def party_bank(party_type: str, party: str) -> dict:
	frappe.has_permission(party_type, "read", party, throw=True)
	return bank_of(party_type, party)


# ---- its payments ------------------------------------------------------------------------------------------------
def make_payment_entries(doc):
	"""One draft Payment Entry (Pay) per beneficiary (party and account), out of its Pay From account into the
	party's, referencing the lines' documents (an Expense Request's, its invoice); the lines' payment set. Lines with
	a payment already (not cancelled) are left as they are. The payments' names."""
	from erpnext.accounts.party import get_party_account

	mode = mode_of_payment(doc)
	groups = {}
	for row in doc.items:
		if row.payment_entry and frappe.db.get_value("Payment Entry", row.payment_entry, "docstatus") in (0, 1):
			continue
		groups.setdefault((row.party_type, row.party, row.account_no or ""), []).append(row)
	made = []
	for (party_type, party, _account), rows in groups.items():
		amount = sum(flt(row.amount) for row in rows)
		pe = frappe.new_doc("Payment Entry")
		pe.payment_type = "Pay"
		pe.company = doc.company
		pe.posting_date = doc.transfer_date or nowdate()
		pe.party_type = party_type
		pe.party = party
		pe.party_name = rows[0].party_name
		pe.mode_of_payment = mode
		pe.paid_from = doc.paid_from
		pe.paid_to = get_party_account(party_type, party, doc.company)
		pe.paid_amount = pe.received_amount = amount
		pe.reference_no = doc.name
		pe.reference_date = doc.transfer_date or nowdate()
		pe.transfer_application = doc.name
		pe.remarks = _("{0}: {1}").format(doc.name, ", ".join(filter(None, (row.description for row in rows))) or doc.purpose)
		for row in rows:
			reference = (row.reference_doctype, row.reference_name)
			if row.reference_doctype == "Expense Request":
				reference = ("Purchase Invoice", invoice_of_request(row.reference_name))
			if reference[0] and reference[1]:
				pe.append("references", {"reference_doctype": reference[0], "reference_name": reference[1], "allocated_amount": flt(row.amount)})
		pe.setup_party_account_field()
		pe.set_missing_values()
		if pe.references:
			pe.set_missing_ref_details()
		pe.set_amounts()
		pe.insert()
		for row in rows:
			row.db_set("payment_entry", pe.name)
		made.append(pe.name)
	return made


def mode_of_payment(doc):
	"""Its payments' mode: the settings', else a bank mode of its Pay From account (Wire Transfer first)."""
	if settings().mode_of_payment:
		return settings().mode_of_payment
	modes = frappe.get_all(
		"Mode of Payment Account", {"company": doc.company, "default_account": doc.paid_from}, pluck="parent", order_by="parent desc"
	)
	return "Wire Transfer" if "Wire Transfer" in modes else (modes[0] if modes else None)


def update_application(name):
	"""Its paid amount and status from its submitted payments: Paid, Partially Paid, else Approved."""
	doc = frappe.get_doc(TRANSFER, name)
	if doc.docstatus != 1 or doc.status in ("Pending Approval", "Rejected"):
		return
	paid = frappe.get_all("Payment Entry", {"transfer_application": name, "docstatus": 1}, ["name", "paid_amount"])
	paid_amount = sum(flt(pe.paid_amount) for pe in paid)
	status = "Paid" if paid_amount and paid_amount >= flt(doc.total) - 0.005 else "Partially Paid" if paid_amount else "Approved"
	doc.db_set({"paid_amount": paid_amount, "status": status})
	doc.notify_update()


def on_payment_change(pe, method=None):
	if pe.get("transfer_application"):
		update_application(pe.transfer_application)


# ---- a bank statement's withdrawal ---------------------------------------------------------------------------------
def match_bank_transaction(bt, method=None):
	"""With Match Bank Transactions on: a withdrawal reconciled with the one submitted, uncleared Payment Entry of a
	Transfer Application out of its account that it equals (the tolerance), dated within a week of it; none or more
	than one: left to the Bank Reconciliation Tool."""
	conf = settings()
	if not conf.auto_match or not flt(bt.withdrawal) or flt(bt.unallocated_amount) <= 0:
		return
	account = frappe.db.get_value("Bank Account", bt.bank_account, "account")
	tolerance = flt(conf.match_tolerance)
	date = getdate(bt.date)
	candidates = frappe.get_all(
		"Payment Entry",
		{
			"docstatus": 1, "payment_type": "Pay", "paid_from": account, "transfer_application": ["is", "set"], "clearance_date": ["is", "not set"],
			"paid_amount": ["between", [flt(bt.withdrawal) - tolerance, flt(bt.withdrawal) + tolerance]],
			"posting_date": ["between", [add_days(date, -7), add_days(date, 7)]],
		},
		["name", "paid_amount", "transfer_application"],
	)
	# (not one another statement line has taken already)
	taken = set(frappe.get_all("Bank Transaction Payments", {"payment_document": "Payment Entry", "payment_entry": ["in", [c.name for c in candidates] or [""]]}, pluck="payment_entry"))
	candidates = [c for c in candidates if c.name not in taken]
	if len(candidates) != 1:
		return
	from erpnext.accounts.doctype.bank_reconciliation_tool.bank_reconciliation_tool import reconcile_vouchers

	pe = candidates[0]
	reconcile_vouchers(bt.name, json.dumps([{"payment_doctype": "Payment Entry", "payment_name": pe.name, "amount": pe.paid_amount}]))
	frappe.get_doc("Bank Transaction", bt.name).add_comment("Info", _("Matched with {0} of {1} (Transfer Application Settings)").format(pe.name, pe.transfer_application))
