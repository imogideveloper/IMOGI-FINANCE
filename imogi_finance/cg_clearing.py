# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""CG Clearing: the money of a Customer Guarantee given its owner, all of it or a part, as often as it takes
(customer_guarantee.py; plan-customer-guarantee.md).

- Invoice: a Payment Entry (Receive) of the customer, paid to the CG account instead of a bank, on their invoices; what they kept or the
  bank took (withheld tax, charges) as its deductions.
- Customer Advance: the same, on no invoice, or on a Sales Order.
- Other Receipt, Internal Transfer, Refund: no customer's payment, approved first (cg_special.py).

A register's balance changes with the register locked: two at once cannot use more than it has. The payment counts as cleared by the
bank (the money came in with the register), so its invoice reads Paid. It goes through every rule a payment typed by hand does;
nothing here writes the ledger or commits."""

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, formatdate, getdate

from imogi_finance import accrual, customer_receipt, payment_state
from imogi_finance import customer_guarantee as cg

CLEARING = "CG Clearing"
INVOICE, ADVANCE = "Invoice", "Customer Advance"
# a register with something left to clear
OPEN = ("Open", "Partially Cleared")
BRANCH_FIELD = "custom_otobitz_branch"


# ---- a register's balance


def move(register, cleared=0.0, reserved=0.0):
	"""The register's cleared and reserved amounts changed by a clearing submitted or cancelled, its outstanding and status after them. The
	register. (Its row is locked and read as last committed, and only it: counting the clearings again would lock those waiting for this
	very row, and one of two people would be told of a deadlock.)"""
	row = frappe.db.get_value(cg.REGISTER, register, ["docstatus", "original_amount", "cleared_amount", "reserved_amount"], as_dict=True, for_update=True)
	cleared, reserved = flt(row.cleared_amount + cleared, 2), flt(row.reserved_amount + reserved, 2)
	outstanding = flt(row.original_amount - cleared, 2)
	if row.docstatus != 1 or cleared < 0 or reserved < 0 or flt(outstanding - reserved, 2) < 0:
		frappe.throw(_("More would be cleared of {0} than it has.").format(frappe.bold(register)), title=_("Over-clearing"))
	doc = frappe.get_doc(cg.REGISTER, register)
	doc.db_set(
		{
			"cleared_amount": cleared,
			"reserved_amount": reserved,
			"outstanding_amount": outstanding,
			"status": "Cleared" if not outstanding else "Partially Cleared" if cleared else "Open",
			"identification_status": "Identified" if not outstanding else "Partially Identified" if cleared else "Unidentified",
		},
		# (open in someone else's browser: told of it)
		notify=True,
	)
	return doc


def available_of(register, lock=False):
	"""What of a register no clearing uses yet."""
	row = frappe.db.get_value(cg.REGISTER, register, ["docstatus", "original_amount", "cleared_amount", "reserved_amount"], as_dict=True, for_update=lock)
	if not row or row.docstatus != 1:
		return 0.0
	return flt(row.original_amount - row.cleared_amount - row.reserved_amount, 2)


# ---- a clearing checked


def values_of(register):
	return {
		"company": register.company,
		"cg_account": register.cg_account,
		"currency": register.currency,
		"sender_name": register.sender_name,
		"bank_description": register.bank_description,
		"available_amount": available_of(register.name),
	}


def fill(doc):
	"""A draft's figures and accounts, whatever was sent, and what is wrong with it."""
	register = frappe.get_doc(cg.REGISTER, doc.cg_register)
	if register.docstatus != 1 or register.status not in OPEN:
		frappe.throw(_("{0} has nothing left to clear (it is {1}).").format(frappe.bold(register.name), _(register.status)))
	doc.update(values_of(register))
	doc.update({"status": "Draft", "payment_entry": None})
	if getdate(doc.posting_date) < getdate(register.posting_date):
		frappe.throw(_("{0} was booked on {1}: it is not cleared before that.").format(frappe.bold(register.name), formatdate(register.posting_date)), title=_("Posting Date"))
	doc.update(dict.fromkeys(("payment_voucher", "journal_entry", "reversal_journal", "reversal_date", "reversal_reason")))
	from imogi_finance import cg_special

	cg_special.clear_fields(doc)
	if doc.clearing_type in cg_special.SPECIAL:
		cg_special.fill(doc, register)
		return finish(doc, register)
	doc.reason = doc.evidence = None
	if not doc.customer:
		frappe.throw(_("Choose the Customer."), frappe.MandatoryError)
	receipts = open_receipts(doc.customer, doc.company)
	doc.has_receipt = cint(bool(receipts))
	if doc.customer_receipt and doc.customer_receipt not in receipts:
		frappe.throw(_("{0} is not an open Customer Receipt of {1}.").format(frappe.bold(doc.customer_receipt), frappe.bold(doc.customer)))
	if doc.clearing_type == INVOICE:
		doc.sales_order = None
		check_invoices(doc)
		check_deductions(doc)
		doc.allocated_total = flt(sum(flt(row.allocated_amount) for row in doc.invoices), 2)
		doc.deduction_total = flt(sum(flt(row.amount) for row in doc.deductions), 2)
		doc.clearing_amount = flt(doc.allocated_total - doc.deduction_total, 2)
	else:
		from erpnext.accounts.party import get_party_account

		doc.set("invoices", [])
		doc.set("deductions", [])
		doc.allocated_total = doc.deduction_total = 0
		doc.receivable_account = get_party_account("Customer", doc.customer, doc.company)
		check_order(doc)
	finish(doc, register)
	doc.duplicate_of = same_payment(doc, register)


def finish(doc, register):
	"""Its amount within what is left, and its branch."""
	if flt(doc.clearing_amount) <= 0:
		frappe.throw(_("Clearing Amount must be above zero."))
	doc.remaining_amount = flt(doc.available_amount - doc.clearing_amount, 2)
	if doc.remaining_amount < 0:
		frappe.throw(
			_("{0} has {1} left; this clears {2}.").format(frappe.bold(register.name), money(doc, doc.available_amount), money(doc, doc.clearing_amount)),
			title=_("More Than the CG"),
		)
	if doc.clearing_type == "Other Receipt" and doc.cost_center:
		doc.branch = cg.branch_of(doc.cost_center) or register.branch
		return
	doc.branch = branch_of(doc, register)
	doc.cost_center = accrual.cost_center_of(doc.branch) or register.cost_center


def money(doc, amount):
	return frappe.bold(frappe.format_value(flt(amount), {"fieldtype": "Currency", "options": "currency"}, doc))


def check_invoices(doc):
	"""Each a submitted, unpaid invoice of this customer, once; at most what is left of it; all on one receivable account (a payment has
	one)."""
	if not doc.invoices:
		frappe.throw(_("Choose the invoices this money pays."))
	billed = billed_by(doc.customer_receipt)
	seen, accounts = set(), set()
	for row in doc.invoices:
		invoice = frappe.db.get_value(
			"Sales Invoice", row.sales_invoice, ["docstatus", "customer", "company", "currency", "outstanding_amount", "debit_to", "posting_date", "due_date", "is_return"], as_dict=True
		)
		where = _("Row {0}: {1}").format(row.idx, frappe.bold(row.sales_invoice))
		if row.sales_invoice in seen:
			frappe.throw(_("{0} is in the table twice.").format(where))
		seen.add(row.sales_invoice)
		if invoice.docstatus != 1 or invoice.is_return or invoice.company != doc.company or invoice.customer != doc.customer:
			frappe.throw(_("{0} is not a submitted invoice of {1}.").format(where, frappe.bold(doc.customer)))
		if invoice.currency != doc.currency:
			frappe.throw(_("{0} is not in the company's currency.").format(where))
		if flt(invoice.outstanding_amount) <= 0:
			frappe.throw(_("{0} is paid already.").format(where), title=_("Paid Already"))
		if billed is not None and row.sales_invoice not in billed:
			frappe.throw(_("{0} is not on {1}.").format(where, frappe.bold(doc.customer_receipt)))
		row.update({"outstanding_amount": invoice.outstanding_amount, "invoice_date": invoice.posting_date, "due_date": invoice.due_date})
		if flt(row.allocated_amount) <= 0:
			frappe.throw(_("{0} has nothing allocated.").format(where))
		row.remaining_amount = flt(flt(invoice.outstanding_amount) - flt(row.allocated_amount), 2)
		if row.remaining_amount < 0:
			frappe.throw(_("{0} has {1} left to pay.").format(where, money(doc, invoice.outstanding_amount)), title=_("More Than the Invoice"))
		accounts.add(invoice.debit_to)
	if len(accounts) > 1:
		frappe.throw(_("These invoices are on different receivable accounts ({0}): clear them apart.").format(", ".join(sorted(accounts))))
	doc.receivable_account = accounts.pop()


def check_deductions(doc):
	for row in doc.deductions:
		if flt(row.amount) <= 0:
			frappe.throw(_("Row {0}: a deduction is above zero.").format(row.idx))
		account = frappe.db.get_value("Account", row.account, ["company", "is_group", "disabled", "account_type"], as_dict=True)
		if account.company != doc.company or account.is_group or account.disabled or account.account_type in ("Receivable", "Payable", "Bank", "Cash") or row.account == doc.cg_account:
			frappe.throw(_("Row {0}: {1} cannot take a deduction. Choose an expense or tax account of {2}.").format(row.idx, frappe.bold(row.account), frappe.bold(doc.company)))


def check_order(doc):
	if not doc.sales_order:
		return
	order = frappe.db.get_value("Sales Order", doc.sales_order, ["docstatus", "customer", "company", "currency", "status"], as_dict=True)
	if order.docstatus != 1 or order.customer != doc.customer or order.company != doc.company or order.status in ("Closed", "Completed") or order.currency != doc.currency:
		frappe.throw(_("{0} is not an open Sales Order of {1}.").format(frappe.bold(doc.sales_order), frappe.bold(doc.customer)))


def branch_of(doc, register):
	"""The payment's branch: its invoices' (one for all of them), the chosen one, the order's; else where the money waits."""
	own = lambda doctype, name: frappe.db.get_value(doctype, name, BRANCH_FIELD) if frappe.get_meta(doctype).has_field(BRANCH_FIELD) else None
	if doc.clearing_type == INVOICE:
		branches = {own("Sales Invoice", row.sales_invoice) for row in doc.invoices}
		return (branches.pop() if len(branches) == 1 else None) or register.branch
	if doc.clearing_type != ADVANCE:
		return register.branch
	return doc.branch or (doc.sales_order and own("Sales Order", doc.sales_order)) or register.branch


def same_payment(doc, register):
	"""A payment of this customer booked otherwise (typed, or synced from AutoExpert) that may be this very money: of its amount, near its
	date, not matched with the bank."""
	return frappe.db.get_value(
		"Payment Entry",
		{
			"docstatus": 1,
			"company": doc.company,
			"payment_type": "Receive",
			"party_type": "Customer",
			"party": doc.customer,
			"received_amount": ["in", list({flt(register.original_amount), flt(doc.clearing_amount)})],
			"posting_date": ["between", [add_days(register.transaction_date, -cg.NEAR), add_days(register.transaction_date, cg.NEAR)]],
			"clearance_date": ["is", "not set"],
			"cg_clearing": ["is", "not set"],
		},
		order_by="posting_date desc",
	)


def lock(doc):
	"""The register, then its invoices, held until this is done, and what is left of them checked as last committed."""
	left = available_of(doc.cg_register, lock=True)
	if flt(doc.clearing_amount - left, 2) > 0:
		frappe.throw(_("{0} has {1} left now: open this again.").format(frappe.bold(doc.cg_register), money(doc, left)), title=_("More Than the CG"))
	for row in sorted(doc.invoices, key=lambda row: row.sales_invoice):
		outstanding = frappe.db.get_value("Sales Invoice", row.sales_invoice, "outstanding_amount", for_update=True)
		if flt(flt(row.allocated_amount) - flt(outstanding), 2) > 0:
			frappe.throw(_("{0} has {1} left to pay now: open this again.").format(frappe.bold(row.sales_invoice), money(doc, outstanding)), title=_("More Than the Invoice"))


# ---- posted, and undone


def make_payment(doc):
	register = frappe.get_doc(cg.REGISTER, doc.cg_register)
	payment = frappe.new_doc("Payment Entry")
	payment.update(
		{
			"payment_type": "Receive",
			"company": doc.company,
			"posting_date": doc.posting_date,
			"party_type": "Customer",
			"party": doc.customer,
			"party_name": frappe.db.get_value("Customer", doc.customer, "customer_name"),
			"paid_from": doc.receivable_account,
			"paid_to": doc.cg_account,
			"paid_amount": doc.clearing_amount,
			"received_amount": doc.clearing_amount,
			"source_exchange_rate": 1,
			"target_exchange_rate": 1,
			"reference_no": register.bank_reference or register.bank_transaction or register.name,
			"reference_date": register.transaction_date,
			"cost_center": doc.cost_center,
			"customer_receipt": doc.customer_receipt,
			"cg_clearing": doc.name,
			"custom_remarks": 1,
			"remarks": " · ".join(filter(None, [f"Customer Guarantee {doc.cg_register}", doc.name, doc.sender_name])),
		}
	)
	for field in (BRANCH_FIELD, "branch"):
		if doc.branch and payment.meta.has_field(field):
			payment.set(field, doc.branch)
	for row in doc.invoices:
		payment.append("references", {"reference_doctype": "Sales Invoice", "reference_name": row.sales_invoice, "allocated_amount": row.allocated_amount})
	if doc.sales_order:
		left = customer_receipt.outstanding_of("Sales Order", doc.sales_order)
		if left > 0:
			payment.append("references", {"reference_doctype": "Sales Order", "reference_name": doc.sales_order, "allocated_amount": min(flt(doc.clearing_amount), left)})
	for row in doc.deductions:
		payment.append("deductions", {"account": row.account, "cost_center": row.cost_center or doc.cost_center, "amount": row.amount, "description": row.description})
	payment.setup_party_account_field()
	payment.set_missing_values()
	payment.set_missing_ref_details()
	payment.set_amounts()
	payment.insert()
	# (what the site's own rules made of it: the money still leaves the CG account, all of it on the invoices)
	if payment.paid_to != doc.cg_account or flt(payment.paid_amount - doc.clearing_amount, 2) or (doc.clearing_type == INVOICE and flt(payment.unallocated_amount, 2)):
		frappe.throw(_("The payment of {0} came out different from this clearing: it was not posted.").format(frappe.bold(doc.customer)))
	payment.submit()
	# (the money is in the bank already, matched with the register's journal: the invoice reads Paid, not In Payment)
	payment.db_set("clearance_date", register.transaction_date)
	payment_state.recompute_for_payment_entry_by_name(payment.name)
	return payment


def cancel_payment(doc):
	if frappe.db.get_value("Payment Entry", doc.payment_entry, "docstatus") == 1:
		payment = frappe.get_doc("Payment Entry", doc.payment_entry)
		payment.flags.ignore_links = True
		payment.cancel()


def detached_from(doc):
	"""What of its invoices' payment is no longer on them."""
	on_them = frappe.get_all(
		"Payment Entry Reference",
		{"parent": doc.payment_entry, "reference_doctype": "Sales Invoice", "reference_name": ["in", [row.sales_invoice for row in doc.invoices]]},
		pluck="allocated_amount",
	)
	return max(flt(flt(doc.allocated_total) - sum(map(flt, on_them)), 2), 0)


def describe_target(doc):
	name = frappe.db.get_value("Customer", doc.customer, "customer_name") or doc.customer
	return " · ".join(filter(None, [_(doc.clearing_type), name, ", ".join(row.sales_invoice for row in doc.invoices) or doc.sales_order, doc.proceed_reason]))


# ---- the invoice paid


def paid_on(invoice):
	"""The clearings an invoice is paid with and what each put on it, the first one first. (As its payments stand: one cancelled or taken off
	the invoice again counts no more, a Customer Advance put on it later does.)"""
	return frappe.db.sql(
		"""select c.name as clearing, c.cg_register as register, c.posting_date as date, p.name as payment, sum(r.allocated_amount) as amount
		from `tabPayment Entry Reference` r
		join `tabPayment Entry` p on p.name = r.parent and p.docstatus = 1
		join `tabCG Clearing` c on c.name = p.cg_clearing
		where r.reference_doctype = 'Sales Invoice' and r.reference_name = %s
		group by c.name, p.name having amount > 0 order by c.posting_date, c.creation""",
		invoice,
		as_dict=True,
	)


def invoice_onload(doc, method=None):
	"""A Sales Invoice's form: what of it was paid from a Customer Guarantee, said between its total and its amount due."""
	if doc.docstatus != 1 or not (rows := paid_on(doc.name)):
		return
	payments = {row.payment for row in rows}
	# (an advance that came from a guarantee is told as that, not twice)
	advance = sum(flt(row.allocated_amount) for row in doc.advances if row.reference_name not in payments)
	doc.set_onload("cg_paid", {"rows": rows, "advance": flt(advance, 2)})


# ---- the form


def open_receipts(customer, company):
	"""The customer's open Customer Receipts, the oldest first."""
	return frappe.get_all(
		customer_receipt.RECEIPT, {"docstatus": 1, "status": ["in", customer_receipt.OPEN], "customer": customer, "company": company}, pluck="name", order_by="posting_date, creation"
	)


def billed_by(receipt):
	"""The invoices a receipt bills (None: no receipt, any)."""
	return set(frappe.get_all("Customer Receipt Item", {"parent": receipt, "reference_doctype": "Sales Invoice"}, pluck="reference_name")) if receipt else None


def open_invoices(customer, company, receipt=None):
	billed = billed_by(receipt)
	return frappe.get_all(
		"Sales Invoice",
		{"docstatus": 1, "is_return": 0, "customer": customer, "company": company, "currency": accrual.company_currency(company), "outstanding_amount": [">", 0], **({} if billed is None else {"name": ["in", list(billed) or [""]]})},
		["name as sales_invoice", "posting_date as invoice_date", "due_date", "outstanding_amount", "debit_to"],
		order_by="posting_date, creation",
	)


def likely(invoices, amount, chosen=None):
	"""The invoices this money most likely pays: the one clicked, else the one of its very amount, else the oldest until it is used up; of one
	receivable account."""
	first = next((row for row in invoices if row.sales_invoice == chosen), None) or next((row for row in invoices if flt(row.outstanding_amount) == flt(amount)), None)
	rows = [first] if first else [row for row in invoices if row.debit_to == invoices[0].debit_to]
	left, found = flt(amount), []
	for row in rows:
		if left <= 0:
			break
		share = min(left, flt(row.outstanding_amount))
		found.append(frappe._dict(row, allocated_amount=share, remaining_amount=flt(row.outstanding_amount - share, 2)))
		left = flt(left - share, 2)
	return found


@frappe.whitelist()
def describe(cg_register: str):
	"""A clearing form's register chosen."""
	register = frappe.get_doc(cg.REGISTER, cg_register)
	register.check_permission("read")
	return values_of(register)


@frappe.whitelist()
def customer_values(cg_register: str, customer: str, customer_receipt: str | None = None, chosen: str | None = None):
	"""A clearing form's customer chosen: their open receipt, and the invoices this money most likely pays."""
	register = frappe.get_doc(cg.REGISTER, cg_register)
	register.check_permission("read")
	frappe.has_permission("Sales Invoice", "read", throw=True)
	receipts = open_receipts(customer, register.company)
	receipt = customer_receipt if customer_receipt in receipts else receipts[0] if receipts else None
	invoices = likely(open_invoices(customer, register.company, receipt), available_of(register.name), chosen)
	return {
		"has_receipt": cint(bool(receipts)),
		"customer_receipt": receipt,
		"invoices": invoices,
		"branch": branch_of(frappe._dict(clearing_type=INVOICE, invoices=invoices), register),
		"register_branch": register.branch,
	}


@frappe.whitelist()
def invoice_details(sales_invoice: str):
	doc = frappe.get_doc("Sales Invoice", sales_invoice)
	doc.check_permission("read")
	return {"invoice_date": doc.posting_date, "due_date": doc.due_date, "outstanding_amount": doc.outstanding_amount}


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def invoice_query(doctype, txt, searchfield, start, page_len, filters):
	"""The customer's unpaid invoices, but those in the table already."""
	billed = billed_by(filters.get("customer_receipt"))
	conditions = [["docstatus", "=", 1], ["is_return", "=", 0], ["outstanding_amount", ">", 0], ["customer", "=", filters.get("customer") or ""], ["company", "=", filters.get("company") or ""]]
	if filters.get("taken"):
		conditions.append(["name", "not in", filters["taken"]])
	if billed is not None:
		conditions.append(["name", "in", list(billed) or [""]])
	plate = plate_of("Sales Invoice")
	rows = frappe.get_list(
		"Sales Invoice",
		filters=conditions,
		or_filters=cg.found_by(txt, "name", *plate, amount="outstanding_amount"),
		fields=["name", "posting_date", "due_date", "outstanding_amount", "grand_total", *plate],
		order_by="posting_date, creation",
		limit_start=start,
		limit_page_length=page_len,
	)
	return [
		(
			row.name,
			cg.told(
				row.posting_date,
				row.outstanding_amount,
				*(row[field] for field in plate),
				_("Jatuh tempo {0}").format(formatdate(row.due_date)) if row.due_date else None,
				_("dari total {0}").format(cg.whole(row.grand_total)) if flt(row.grand_total - row.outstanding_amount, 2) > 0 else None,
			),
		)
		for row in rows
	]


def plate_of(doctype):
	"""The car's plate, where the site has it: what a workshop knows an invoice by."""
	return ["custom_plat_nomor"] if frappe.get_meta(doctype).has_field("custom_plat_nomor") else []


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def register_query(doctype, txt, searchfield, start, page_len, filters):
	"""The registers with something left to clear, the oldest first: what is left, and who sent it."""
	rows = frappe.get_list(
		cg.REGISTER,
		filters=[["docstatus", "=", 1], ["status", "in", OPEN]],
		or_filters=cg.found_by(txt, "name", "sender_name", "bank_description", "bank_reference", amount="outstanding_amount"),
		fields=["name", "transaction_date", "outstanding_amount", "reserved_amount", "sender_name", "bank_description", "bank_ledger"],
		order_by="transaction_date, creation",
		limit_start=start,
		limit_page_length=page_len,
	)
	left = lambda row: flt(row.outstanding_amount - row.reserved_amount, 2)
	return [(row.name, cg.told(row.transaction_date, left(row), row.sender_name, row.bank_description or row.bank_ledger)) for row in rows if left(row) > 0]


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def customer_query(doctype, txt, searchfield, start, page_len, filters):
	"""The customers, those with unpaid invoices first and how much they owe; found by an unpaid invoice's number or plate too."""
	unpaid = {"docstatus": 1, "is_return": 0, "outstanding_amount": [">", 0], "company": filters.get("company") or ["is", "set"]}
	invoices = "Sales Invoice"
	can = frappe.has_permission(invoices, "read")
	owed = {
		row.customer: row
		for row in (frappe.get_list(invoices, unpaid, ["customer", {"COUNT": "name", "as": "count"}, {"SUM": "outstanding_amount", "as": "amount"}], group_by="customer", order_by=None, limit_page_length=0) if can else [])
	}
	like = cg.found_by(txt, "name", "customer_name", "mobile_no")
	if txt and can and (of := frappe.get_list(invoices, unpaid, or_filters=cg.found_by(txt, "name", *plate_of(invoices), amount="outstanding_amount"), pluck="customer", limit_page_length=0)):
		like.append(["name", "in", list(set(of))])
	look = lambda among, **values: frappe.get_list("Customer", [["disabled", "=", 0], ["name", among, list(owed) or [""]]], ["name", "customer_name", "mobile_no"], or_filters=like, order_by="customer_name", **values)
	start, page_len = cint(start), cint(page_len)
	owing = look("in", limit_page_length=0)
	rows = owing[start : start + page_len]
	if len(rows) < page_len:
		rows += look("not in", limit_start=max(start - len(owing), 0), limit_page_length=page_len - len(rows))
	return [(row.name, told_of(row, owed.get(row.name), can)) for row in rows]


def told_of(customer, owes, known=True):
	"""(in the same two columns as a document: how many unpaid, how much)"""
	first = [_("{0} belum lunas").format(owes.count), cg.whole(owes.amount)] if owes else [_("Tidak ada tagihan") if known else "-", "-"]
	return " · ".join([*first, *filter(None, [customer.customer_name if customer.customer_name != customer.name else None, customer.mobile_no])])


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def receipt_query(doctype, txt, searchfield, start, page_len, filters):
	"""The customer's open Customer Receipts: what is left of each."""
	rows = frappe.get_list(
		customer_receipt.RECEIPT,
		filters=[["name", "in", open_receipts(filters.get("customer") or "", filters.get("company") or "") or [""]]],
		or_filters=cg.found_by(txt, "name", "customer_ref", amount="outstanding_amount"),
		fields=["name", "posting_date", "outstanding_amount", "customer_ref", "status"],
		order_by="posting_date, creation",
		limit_start=start,
		limit_page_length=page_len,
	)
	return [(row.name, cg.told(row.posting_date, row.outstanding_amount, row.customer_ref, _(row.status))) for row in rows]


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def order_query(doctype, txt, searchfield, start, page_len, filters):
	"""The customer's open orders: what of each is not paid in advance yet. (One billed in full is paid on its invoice.)"""
	plate = plate_of("Sales Order")
	rows = frappe.get_list(
		"Sales Order",
		filters=[["docstatus", "=", 1], ["customer", "=", filters.get("customer") or ""], ["company", "=", filters.get("company") or ""], ["status", "not in", ["Closed", "Completed"]], ["per_billed", "<", 100]],
		or_filters=cg.found_by(txt, "name", *plate, amount="grand_total"),
		fields=["name", "transaction_date", "rounded_total", "grand_total", "advance_paid", "status", *plate],
		order_by="transaction_date desc, creation desc",
		limit_start=start,
		limit_page_length=page_len,
	)
	left = lambda row: max(flt(row.rounded_total or row.grand_total) - flt(row.advance_paid), 0)
	return [(row.name, cg.told(row.transaction_date, left(row), *(row[field] for field in plate), _(row.status))) for row in rows]


def describe_payment(name):
	"""A payment in one line, to know it without opening it."""
	row = name and frappe.db.get_value("Payment Entry", name, ["posting_date", "paid_amount", "mode_of_payment", "reference_no", "paid_to"], as_dict=True)
	return cg.told(row.posting_date, row.paid_amount, row.mode_of_payment, row.reference_no, row.paid_to) if row else None
