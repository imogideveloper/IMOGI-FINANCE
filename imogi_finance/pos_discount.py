# Copyright (c) 2026, Imogi and contributors
"""The discount types a till may offer, so the cashier picks one instead of typing a number.

ERPNext's POS cart has an "Add Discount" box that takes a free percentage. That is right for a
one-off, and wrong for a standing arrangement: a 30% staff discount typed by hand is a number
somebody can mistype, nobody can report on, and no one can change in one place when it moves.

A row here is one named arrangement -- Karyawan 30%, Padel 15% -- optionally limited to the
outlets it belongs to. `pos_discount.js` turns the list into a dropdown in that same box; the
percentage still lands in `additional_discount_percentage`, so the invoice, the print format and
every report treat it exactly as a typed discount.

**Why the ledger needs help here.** A POS Invoice posts nothing; the ledger is written when the
Closing Entry merges it into a Sales Invoice, and `merge_pos_invoice_into()` flattens the discount
away first -- `item.rate = item.net_rate`, `price_list_rate = 0`, then
`additional_discount_percentage = 0` and `discount_amount = 0`. By the time any GL entry exists the
discount is already inside the rate, so revenue is simply booked lower and the potongan appears
nowhere. No ERPNext setting recovers it: POS Invoice does not even carry
`additional_discount_account`, and the Sales Invoice that does is created after the flattening.

So the discount is put back as a reclass of its own: one Journal Entry per consolidated Sales
Invoice, debiting each discount type's account and crediting the income accounts the sale actually
used. Profit does not move -- both sides are revenue -- but the Trial Balance can finally show
turnover gross and the potongan beside it. The entry is cancelled with its invoice.

Only the part of the discount that really reduced income is reclassed. With PB1 included in the
price, a 1.800 discount on a 6.000 bill lowers revenue by 1.636,36 and tax by 163,64; the tax was
never earned and has no business in a revenue account.
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import flt

DOCTYPE = "IMOGI POS Discount"
PROFILE_DOCTYPE = "IMOGI POS Discount Profile"


@frappe.whitelist()
def get_discounts(pos_profile: str | None = None) -> list[dict]:
	"""The enabled discount types this till may offer, highest first."""
	rows = frappe.get_all(
		DOCTYPE,
		filters={"disabled": 0},
		fields=["name", "title", "discount_percentage"],
		order_by="discount_percentage desc, title asc",
	)
	if not rows:
		return []

	limits: dict[str, set] = {}
	for link in frappe.get_all(
		PROFILE_DOCTYPE,
		filters={"parent": ["in", [row.name for row in rows]], "parenttype": DOCTYPE},
		fields=["parent", "pos_profile"],
	):
		limits.setdefault(link.parent, set()).add(link.pos_profile)

	out = []
	for row in rows:
		allowed = limits.get(row.name)
		# a row that names no profile is offered at every outlet
		if allowed and pos_profile not in allowed:
			continue
		out.append({"title": row.title, "discount_percentage": flt(row.discount_percentage)})
	return out


# ---------------------------------------------------------------- the ledger entry

JOURNAL_FIELD = "imf_discount_journal"
TYPE_FIELD = "imf_discount_type"


def income_reduction(invoice) -> float:
	"""How much of this invoice's discount actually came out of revenue.

	Applied on Net Total the whole discount did; applied on Grand Total it came out of revenue and
	tax in the proportion they make up that total.
	"""
	discount = flt(invoice.get("discount_amount"))
	if not discount:
		return 0.0
	if invoice.get("apply_discount_on") == "Net Total":
		return discount
	grand = flt(invoice.get("grand_total"))
	if not grand:
		return 0.0
	return discount * flt(invoice.get("net_total")) / grand


def _sources(sales_invoice: str) -> list:
	"""The POS Invoices behind a consolidated Sales Invoice that carried a discount type."""
	names = frappe.get_all(
		"POS Invoice",
		filters={"consolidated_invoice": sales_invoice, "docstatus": 1},
		pluck="name",
	)
	return [frappe.get_doc("POS Invoice", name) for name in names]


def build_entry(doc) -> dict:
	"""{discount account: amount}, {income account: amount}, per the invoices behind this one."""
	debits: dict[str, float] = {}
	credits: dict[str, float] = {}

	for invoice in _sources(doc.name):
		kind = invoice.get(TYPE_FIELD)
		if not kind:
			# a discount typed by hand has no arrangement behind it and no account to carry it
			continue
		account = frappe.db.get_value(DOCTYPE, kind, "discount_account")
		if not account:
			continue

		amount = income_reduction(invoice)
		if not amount:
			continue

		debits[account] = debits.get(account, 0) + amount

		# credited back to the very accounts the sale was booked to, split as the sale was
		net_total = flt(invoice.net_total)
		for row in invoice.items:
			if not row.income_account or not net_total:
				continue
			share = flt(row.net_amount) / net_total
			credits[row.income_account] = credits.get(row.income_account, 0) + amount * share

	return {"debits": debits, "credits": credits}


def post_from_merge_log(doc, method=None):
	"""Entry point: the Closing Entry has finished merging and linked its POS Invoices.

	Not the Sales Invoice's own on_submit -- `update_pos_invoices()` runs after that, so at
	invoice-submit time nothing points at the invoice yet and there is nothing to find.
	"""
	if not doc.get("consolidated_invoice"):
		return
	invoice = frappe.get_doc("Sales Invoice", doc.consolidated_invoice)
	if invoice.docstatus != 1:
		return
	post_discount_journal(invoice)


def post_discount_journal(doc, method=None):
	"""One Journal Entry for the discounts inside a consolidated Sales Invoice."""
	if not doc.get("is_consolidated"):
		return
	if doc.get(JOURNAL_FIELD):
		return

	plan = build_entry(doc)
	precision = frappe.get_precision("Journal Entry Account", "debit_in_account_currency") or 2
	debits = {k: flt(v, precision) for k, v in plan["debits"].items() if flt(v, precision)}
	credits = {k: flt(v, precision) for k, v in plan["credits"].items() if flt(v, precision)}
	if not debits or not credits:
		return

	# rounding the two sides separately can leave them a minor unit apart; the credit side
	# carries the difference, since it is the one that was split across several accounts
	gap = flt(sum(debits.values()) - sum(credits.values()), precision)
	if gap:
		biggest = max(credits, key=credits.get)
		credits[biggest] = flt(credits[biggest] + gap, precision)

	cost_center = _cost_center(doc)
	entry = frappe.new_doc("Journal Entry")
	entry.voucher_type = "Journal Entry"
	entry.company = doc.company
	entry.posting_date = doc.posting_date
	entry.user_remark = _("Potongan penjualan POS {0}").format(doc.name)

	for account, amount in debits.items():
		entry.append("accounts", {"account": account, "debit_in_account_currency": amount,
			"cost_center": cost_center})
	for account, amount in credits.items():
		entry.append("accounts", {"account": account, "credit_in_account_currency": amount,
			"cost_center": cost_center})

	entry.flags.ignore_permissions = True
	entry.insert()
	entry.submit()

	doc.db_set(JOURNAL_FIELD, entry.name, update_modified=False)


def cancel_discount_journal(doc, method=None):
	"""The reclass goes when the invoice behind it goes."""
	name = doc.get(JOURNAL_FIELD)
	if not name or not frappe.db.exists("Journal Entry", name):
		return
	entry = frappe.get_doc("Journal Entry", name)
	if entry.docstatus == 1:
		entry.flags.ignore_permissions = True
		# the invoice still points at this entry, and that link is exactly what
		# check_no_back_links_exist() refuses a cancel over -- the link is ours and is cleared
		# a moment later, so it is not a reason to keep a reversed sale's discount on the books
		entry.flags.ignore_links = True
		entry.cancel()
	# cleared only once the cancel went through: a failure should leave the link visible
	doc.db_set(JOURNAL_FIELD, None, update_modified=False)


def _cost_center(doc) -> str | None:
	profile = frappe.db.get_value(
		"POS Invoice", {"consolidated_invoice": doc.name}, "pos_profile"
	)
	if profile:
		center = frappe.db.get_value("POS Profile", profile, "cost_center")
		if center:
			return center
	return doc.get("cost_center") or frappe.db.get_value("Company", doc.company, "cost_center")
