# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""Customer Receipt (kuitansi tagihan): what a customer is billed, before they pay — submitted Sales Invoices (or
Sales Orders, a down payment) of one branch — and the payments made against it, until paid.

- Branch: a cost center's branch is the one its group is mapped to in Customer Receipt Settings (AAT-001 Bintaro →
  Toyota Trust Bintaro); an invoice's or order's, its cost center's (its own, else its items'). A receipt is of one
  branch, and so are its payments.
- A customer's payment (Payment Entry, Receive) goes through their receipt (Customer Receipt Settings: required):
  without one, it is refused while the customer has an open receipt in its branch; with one, it can't be more than
  the receipt's outstanding nor pay invoices not on it (unless the settings allow a payment beyond its receipt).
  Submitted, it is the receipt's: its payments, paid and outstanding amounts and status follow (cancelled, undone).
- Materai: a receipt above the settings' amount needs one, physical (stuck on the print) or e-materai (recorded
  with its serial number; its cost booked by a journal)."""

import frappe
from frappe import _
from frappe.utils import flt, fmt_money, getdate, nowdate

SETTINGS = "Customer Receipt Settings"
RECEIPT = "Customer Receipt"
OPEN = ("Issued", "Partially Paid")


def settings():
	return frappe.get_cached_doc(SETTINGS)


# ---- branches ----------------------------------------------------------------------------------------------------
def branch_of_cost_center(cost_center):
	"""The branch a cost center is in: the one mapped to it or to its nearest group above it (None: none mapped)."""
	if not cost_center:
		return None
	mapped = {row.cost_center: row.branch for row in settings().branches}
	if not mapped:
		return None
	bounds = frappe.db.get_value("Cost Center", cost_center, ["lft", "rgt"], as_dict=True)
	if not bounds:
		return None
	# (itself and its groups, nearest first)
	for name in frappe.get_all(
		"Cost Center", {"lft": ["<=", bounds.lft], "rgt": [">=", bounds.rgt]}, pluck="name", order_by="lft desc"
	):
		if name in mapped:
			return mapped[name]
	return None


def branch_of(doctype, name):
	"""An invoice's or order's branches: its cost center's, else its items' (a set: more than one, a mixed document)."""
	header = frappe.db.get_value(doctype, name, "cost_center")
	centers = [header] if header else frappe.get_all(f"{doctype} Item", {"parent": name}, pluck="cost_center", distinct=True)
	return {branch for branch in map(branch_of_cost_center, filter(None, centers)) if branch}


# ---- a billed invoice / order ------------------------------------------------------------------------------------
def outstanding_of(doctype, name):
	"""What is still to be paid on an invoice (its outstanding) or an order (its total less its advances)."""
	if doctype == "Sales Invoice":
		return flt(frappe.db.get_value(doctype, name, "outstanding_amount"))
	order = frappe.db.get_value(doctype, name, ["rounded_total", "grand_total", "advance_paid"], as_dict=True) or {}
	return max(0, flt(order.get("rounded_total") or order.get("grand_total")) - flt(order.get("advance_paid")))


def description_of(doctype, name):
	"""What a document is for, one line: its cars ("TOYOTA AGYA 1.2 G BENSIN-AT B 2726 FOI"; auto_trust's reading of
	them, where installed), else its items' names."""
	try:
		purpose = frappe.get_attr("auto_trust.jinja.payment_purpose")(
			frappe._dict(references=[frappe._dict(reference_doctype=doctype, reference_name=name)])
		)
		lines = [" ".join(filter(None, [line.title, line.plate])) for line in purpose.lines]
	except (ImportError, AttributeError):
		lines = [(row or "").upper() for row in frappe.get_all(f"{doctype} Item", {"parent": name}, pluck="item_name", order_by="idx")]
	lines = list(dict.fromkeys(filter(None, lines)))
	return (lines[0] + (_(" and {0} more").format(len(lines) - 1) if len(lines) > 1 else "")) if lines else ""


@frappe.whitelist()
def reference_details(doctype: str, name: str) -> dict:
	"""A billed document's date, what it is for and what is still to be paid on it (the form's row)."""
	if doctype not in ("Sales Invoice", "Sales Order"):
		frappe.throw(_("A receipt bills Sales Invoices or Sales Orders."))
	frappe.has_permission(doctype, "read", name, throw=True)
	date = frappe.db.get_value(doctype, name, "posting_date" if doctype == "Sales Invoice" else "transaction_date")
	outstanding = outstanding_of(doctype, name)
	return {"reference_date": date, "description": description_of(doctype, name), "outstanding_amount": outstanding, "amount": outstanding}


# ---- from an invoice / order -------------------------------------------------------------------------------------
@frappe.whitelist()
def make_receipt(source_doctype: str, source_name: str) -> dict:
	"""A new receipt billing an invoice or an order (its button), with the customer's other open ones of its branch
	to add if wanted (not added: one receipt, one bill)."""
	if source_doctype not in ("Sales Invoice", "Sales Order"):
		frappe.throw(_("A receipt bills Sales Invoices or Sales Orders."))
	source = frappe.get_doc(source_doctype, source_name)
	source.check_permission("read")
	if source.docstatus != 1:
		frappe.throw(_("{0} is not submitted.").format(source_name))
	receipt = frappe.new_doc(RECEIPT)
	receipt.company = source.company
	receipt.customer = source.customer
	receipt.customer_name = source.customer_name
	receipt.bill_for = source_doctype
	receipt.due_date = source.get("due_date") or source.get("delivery_date")
	receipt.customer_ref = source.get("po_no")
	receipt.append("items", {"reference_doctype": source_doctype, "reference_name": source_name, **reference_details(source_doctype, source_name)})
	receipt.run_method("set_missing_values")
	return receipt.as_dict()


# ---- its payments ------------------------------------------------------------------------------------------------
@frappe.whitelist()
def make_payment_entry(
	receipt: str, amount: float, mode_of_payment: str, paid_to: str, posting_date: str | None = None,
	reference_no: str | None = None, reference_date: str | None = None,
) -> str:
	"""A draft Payment Entry (Receive) of the receipt: its amount over the receipt's invoices / orders, the oldest
	first, each up to what is still to be paid on it. Its name (opened to be checked and submitted)."""
	from erpnext.accounts.party import get_party_account

	doc = frappe.get_doc(RECEIPT, receipt)
	doc.check_permission("write")
	amount = flt(amount)
	if doc.docstatus != 1 or doc.status not in OPEN:
		frappe.throw(_("{0} is not open for payment.").format(receipt))
	if amount <= 0 or (amount - flt(doc.outstanding_amount) > 0.005 and not settings().allow_mixed_payment):
		frappe.throw(_("Amount must be more than 0 and at most the receipt's outstanding {0}.").format(fmt_money(doc.outstanding_amount, currency=currency_of(doc))))

	pe = frappe.new_doc("Payment Entry")
	pe.payment_type = "Receive"
	pe.company = doc.company
	pe.posting_date = posting_date or nowdate()
	pe.mode_of_payment = mode_of_payment
	pe.party_type = "Customer"
	pe.party = doc.customer
	pe.party_name = doc.customer_name
	pe.paid_from = get_party_account("Customer", doc.customer, doc.company)
	pe.paid_to = paid_to
	pe.paid_amount = pe.received_amount = amount
	pe.reference_no = reference_no or doc.name
	pe.reference_date = reference_date or pe.posting_date
	pe.customer_receipt = doc.name
	pe.branch = doc.branch
	left = amount
	rows = sorted(doc.items, key=lambda row: (getdate(row.reference_date) if row.reference_date else getdate(nowdate()), row.idx))
	for row in rows:
		if left <= 0:
			break
		share = min(left, outstanding_of(row.reference_doctype, row.reference_name), flt(row.amount) - collected_on(doc.name, row))
		if share <= 0:
			continue
		pe.append("references", {"reference_doctype": row.reference_doctype, "reference_name": row.reference_name, "allocated_amount": share})
		left -= share
	pe.setup_party_account_field()
	pe.set_missing_values()
	pe.set_missing_ref_details()
	pe.set_amounts()
	pe.insert()
	return pe.name


def collected_on(receipt, row):
	"""What the receipt's submitted payments have put on one of its invoices / orders."""
	return flt(
		frappe.db.sql(
			"""select sum(ref.allocated_amount) from `tabPayment Entry Reference` ref
			join `tabPayment Entry` pe on pe.name = ref.parent
			where pe.docstatus = 1 and pe.customer_receipt = %s and ref.reference_doctype = %s and ref.reference_name = %s""",
			(receipt, row.reference_doctype, row.reference_name),
		)[0][0]
	)


def currency_of(doc):
	return frappe.get_cached_value("Company", doc.company, "default_currency")


def update_receipt(receipt):
	"""A receipt's payments (its submitted Payment Entries), paid and outstanding amounts and status, again."""
	doc = frappe.get_doc(RECEIPT, receipt)
	if doc.docstatus != 1:
		return
	payments = frappe.get_all(
		"Payment Entry", {"customer_receipt": receipt, "docstatus": 1},
		["name", "posting_date", "mode_of_payment", "reference_no", "paid_amount"], order_by="posting_date, creation",
	)
	doc.set("payments", [])
	for pe in payments:
		doc.append("payments", {"payment_entry": pe.name, "posting_date": pe.posting_date, "mode_of_payment": pe.mode_of_payment, "reference_no": pe.reference_no, "amount": pe.paid_amount})
	doc.paid_amount = sum(flt(pe.paid_amount) for pe in payments)
	doc.outstanding_amount = max(0, flt(doc.total_amount) - flt(doc.paid_amount))
	doc.status = "Paid" if doc.outstanding_amount <= 0.005 else "Partially Paid" if doc.paid_amount else "Issued"
	doc.flags.ignore_validate_update_after_submit = True
	doc.save(ignore_permissions=True)


# ---- Payment Entry (doc_events) ----------------------------------------------------------------------------------
def payment_branch(pe):
	"""A payment's branch: its receipt's, else its own, else its invoices' / orders' (one of them)."""
	if pe.get("customer_receipt"):
		return frappe.db.get_value(RECEIPT, pe.customer_receipt, "branch")
	if pe.get("branch"):
		return pe.branch
	for ref in pe.get("references") or []:
		if ref.reference_doctype in ("Sales Invoice", "Sales Order"):
			branches = branch_of(ref.reference_doctype, ref.reference_name)
			if branches:
				return sorted(branches)[0]
	return settings().default_branch or None


def validate_payment(pe, method=None):
	"""A customer's payment through their receipt (see the module's note)."""
	if pe.payment_type != "Receive" or pe.party_type != "Customer" or not pe.party:
		return
	conf = settings()
	if not pe.get("customer_receipt"):
		pe.branch = payment_branch(pe) or pe.get("branch")
		if not conf.receipt_required:
			return
		filters = {"docstatus": 1, "status": ["in", OPEN], "customer": pe.party, "company": pe.company}
		if pe.branch:
			filters["branch"] = pe.branch
		open_receipts = frappe.get_all(RECEIPT, filters, ["name", "outstanding_amount"], order_by="posting_date")
		if open_receipts:
			frappe.throw(
				_("{0} has an open Customer Receipt{1}: {2}. A payment from them goes through it: choose it in Customer Receipt (or use the receipt's Create Payment Entry).").format(
					frappe.bold(pe.party_name or pe.party),
					_(" in {0}").format(pe.branch) if pe.branch else "",
					", ".join(frappe.bold(row.name) for row in open_receipts),
				),
				title=_("Customer Receipt Required"),
			)
		return

	receipt = frappe.get_doc(RECEIPT, pe.customer_receipt)
	if receipt.docstatus != 1 or (receipt.status not in OPEN and pe.docstatus == 0):
		frappe.throw(_("{0} is not open for payment (it is {1}).").format(frappe.bold(receipt.name), _(receipt.status)))
	if receipt.customer != pe.party or receipt.company != pe.company:
		frappe.throw(_("{0} is {1}'s receipt, not {2}'s.").format(frappe.bold(receipt.name), receipt.customer_name, pe.party_name or pe.party))
	pe.branch = receipt.branch
	if conf.allow_mixed_payment:
		return
	# (at most what is left on the receipt, this payment's earlier submission not counted twice)
	others = flt(
		frappe.db.sql(
			"select sum(paid_amount) from `tabPayment Entry` where docstatus = 1 and customer_receipt = %s and name != %s",
			(receipt.name, pe.name or ""),
		)[0][0]
	)
	left = flt(receipt.total_amount) - others
	if flt(pe.paid_amount) - left > 0.005:
		frappe.throw(
			_("{0} has {1} left to pay; this payment is {2}.").format(
				frappe.bold(receipt.name), fmt_money(left, currency=currency_of(receipt)), fmt_money(pe.paid_amount, currency=currency_of(receipt))
			),
			title=_("More Than the Receipt"),
		)
	billed = {(row.reference_doctype, row.reference_name) for row in receipt.items}
	for ref in pe.references:
		if ref.reference_doctype in ("Sales Invoice", "Sales Order") and (ref.reference_doctype, ref.reference_name) not in billed:
			frappe.throw(
				_("Row {0}: {1} is not on {2}. A payment through a receipt pays the invoices / orders it bills.").format(ref.idx, frappe.bold(ref.reference_name), frappe.bold(receipt.name)),
				title=_("Not on the Receipt"),
			)


def on_payment_change(pe, method=None):
	"""A receipt's payment submitted or cancelled: the receipt follows."""
	if pe.get("customer_receipt"):
		update_receipt(pe.customer_receipt)


# ---- e-materai ---------------------------------------------------------------------------------------------------
@frappe.whitelist()
def record_e_materai(receipt: str, serial: str, stamp_date: str | None = None, image: str | None = None) -> str:
	"""A receipt's e-materai recorded (its serial number, date and image) and its cost booked: a journal debiting the
	settings' e-materai expense and crediting the account it was paid from, of the receipt's branch. The journal's
	name."""
	doc = frappe.get_doc(RECEIPT, receipt)
	doc.check_permission("write")
	conf = settings()
	if doc.docstatus != 1 or doc.stamp_type != "E-materai":
		frappe.throw(_("{0} is not an issued receipt with an e-materai.").format(receipt))
	if doc.stamp_journal_entry:
		frappe.throw(_("{0}'s e-materai is already recorded ({1}).").format(receipt, doc.stamp_journal_entry))
	if not (serial or "").strip():
		frappe.throw(_("Enter the e-materai's serial number."))
	if not (conf.stamp_expense_account and conf.stamp_credit_account and flt(conf.stamp_cost)):
		frappe.throw(_("Set the e-materai cost and its two accounts in {0} first.").format(frappe.bold(_(SETTINGS))), title=_("E-materai Not Set Up"))
	cost_center = frappe.get_cached_value("Company", doc.company, "cost_center")
	je = frappe.get_doc({
		"doctype": "Journal Entry",
		"voucher_type": "Journal Entry",
		"company": doc.company,
		"posting_date": stamp_date or nowdate(),
		"user_remark": _("E-materai {0} for {1} ({2})").format(serial.strip(), doc.name, doc.customer_name),
		"cheque_no": serial.strip(),
		"cheque_date": stamp_date or nowdate(),
		"accounts": [
			{"account": conf.stamp_expense_account, "debit_in_account_currency": flt(conf.stamp_cost), "cost_center": cost_center},
			{"account": conf.stamp_credit_account, "credit_in_account_currency": flt(conf.stamp_cost), "cost_center": cost_center},
		],
	})
	je.insert()
	je.submit()
	doc.db_set({"stamp_serial": serial.strip(), "stamp_date": stamp_date or nowdate(), "stamp_image": image, "stamp_journal_entry": je.name})
	return je.name
