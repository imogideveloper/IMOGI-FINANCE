# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""Open Advances: money paid or received before its invoice, and how much of it is still not set against
one. From ERPNext's Payment Ledger (a payment's part not allocated to an invoice stays against the payment
itself): down payments to suppliers and from customers (Payment Entry, Journal Entry); and the employees'
advances (HRMS Employee Advance: paid less claimed and returned). An advance left unallocated keeps the party's
balance wrong (the invoice owed in full though partly paid): the ones open longest first.

Direction and the sign of "outstanding" (rewritten 2026-12-29 - see the bug this replaced, below):

Payment Ledger Entry's own `amount`/`amount_in_account_currency` is already signed by ERPNext itself
(get_payment_ledger_entries() in erpnext/accounts/utils.py): for a Payable-type account, credit-debit;
for a Receivable-type account, debit-credit. That single convention already encodes direction correctly
for every party type and every voucher type (Payment Entry's own payment_type, Journal Entry's own
debit/credit) - a Supplier "Pay" and a Customer "Receive" (both genuinely ADD to an open advance) land
negative; a Supplier "Receive" and a Customer "Pay" (both a refund, REDUCING one) land positive. This
report negates that sign once for display, so a genuine open advance reads positive and a refund with
nothing left to reduce reads negative - never derived from party_type alone, which was the original bug
(every voucher was labelled "Paid" unless the party itself was a Customer, so a supplier refund displayed
as if it were a brand new supplier advance).

Netting a refund against its original advance - confirmed live against ERPNext's own test suite
(erpnext/accounts/doctype/payment_reconciliation/test_payment_reconciliation.py,
test_advance_reverse_payment_against_payment_for_supplier) - happens entirely through
against_voucher_type/against_voucher_no: Payment Reconciliation treats the refund (the wrong-direction
entry) as the "invoice" and the original advance as the "payment" being allocated to it; reconciling adds
a new Payment Ledger Entry row keyed by the ORIGINAL advance's own voucher_no but pointing
against_voucher_no at the refund, and cancels out the original advance's own self-reference with an
equal, opposite entry. Grouping every row (from any voucher) by (against_voucher_type, against_voucher_no)
and summing the signed amount - exactly erpnext.accounts.utils.QueryPaymentLedger's own
query_voucher_outstanding() - therefore nets a reconciled refund against its original advance
automatically, with no need to know which side the Payment Entry Reference row actually lives on.

A refund with no such reconciled reference at all (confirmed live: this is the common case here -
suppliers/customers are refunded with a plain Payment Entry, never routed through Payment
Reconciliation) keeps its own against_voucher pointing at itself, exactly like a fresh advance - the
one thing that distinguishes it structurally is the sign of that self-reference, which is positive
(a reducing-direction voucher with nothing to reduce yet). Those are deliberately kept as their OWN row
("Refund - Unmatched"/status "Unmatched") instead of being matched to whichever older advance happens to
share the same amount - requested explicitly (2026-12-29) after confirming ERPNext itself never infers
that link from the amount alone, only from an actual reconciled reference."""

import frappe
from frappe import _
from frappe.utils import date_diff, flt, today

# Employee Advance's own doctype already nets a refund against its own advance within one document
# (return_amount, below) - these doctypes carry no such link for an ad-hoc Payment Entry/Journal Entry
# advance, so an unmatched refund has nothing of its own to be matched against here at all.
#
# Plain English, same convention as "Open"/"Partly"/"Settled" above it - the report's own execute()
# filters on this literal value, and open_advances.js's own formatter() translates it for display
# (__(value)) exactly like every other status, so it is deliberately NOT wrapped in _() here.
UNMATCHED_LABEL = "Refund - Unmatched"


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.company:
		return [], []
	rows = ledger_advances(filters) + employee_advances(filters)
	for row in rows:
		row["days"] = date_diff(today(), row["posting_date"])
	if filters.status == "Open":
		rows = [row for row in rows if row["status"] != "Settled"]
	elif filters.status:
		rows = [row for row in rows if row["status"] == filters.status]
	if filters.party_type:
		rows = [row for row in rows if row["party_type"] == filters.party_type]
	if filters.party:
		rows = [row for row in rows if row["party"] == filters.party]
	rows.sort(key=lambda row: (row["status"] == "Settled", -row["days"]))
	return columns(), rows, None, None, summary(rows, filters.company)


def ledger_advances(filters):
	"""Every Payment Entry/Journal Entry row that was ever its own `against_voucher` (self-referenced -
	the signature of an advance: some part of it was never tied to a specific invoice) within the date
	window, with its CURRENT net position - summed from every Payment Ledger Entry that targets it as
	`against_voucher`, from any voucher, at any date - not just its own original self-reference. That is
	what actually nets a reconciled refund against its original advance (see the module docstring); it is
	also why outstanding is computed over the account's full history rather than re-filtered to the
	report's own date window - a later reconciliation (or a later invoice allocation) still has to reduce
	what is shown as open today, exactly as ERPNext's own ledger balance does."""
	candidates = frappe.db.sql(
		"""select distinct p.voucher_type, p.voucher_no, p.party_type, p.party, p.account
		from `tabPayment Ledger Entry` p
		where p.company = %(company)s and p.delinked = 0
			and p.voucher_type in ('Payment Entry', 'Journal Entry')
			and p.posting_date between %(from_date)s and %(to_date)s
			and ifnull(p.party, '') != ''
			and p.against_voucher_type = p.voucher_type and p.against_voucher_no = p.voucher_no
			-- (an employee's advance is its Employee Advance, below: not its payment again)
			and p.voucher_no not in (
				select parent from `tabPayment Entry Reference` where reference_doctype = 'Employee Advance'
				union select parent from `tabJournal Entry Account` where reference_type = 'Employee Advance'
			)""",
		filters,
		as_dict=True,
	)
	if not candidates:
		return []

	rows_out = []
	for c in candidates:
		totals = frappe.db.sql(
			"""select
				(select min(posting_date) from `tabPayment Ledger Entry`
					where voucher_type = %(voucher_type)s and voucher_no = %(voucher_no)s
						and party_type = %(party_type)s and party = %(party)s and account = %(account)s
						and delinked = 0) as posting_date,
				(select sum(amount_in_account_currency) from `tabPayment Ledger Entry`
					where voucher_type = %(voucher_type)s and voucher_no = %(voucher_no)s
						and party_type = %(party_type)s and party = %(party)s and account = %(account)s
						and delinked = 0) as voucher_total,
				(select sum(amount_in_account_currency) from `tabPayment Ledger Entry`
					where against_voucher_type = %(voucher_type)s and against_voucher_no = %(voucher_no)s
						and party_type = %(party_type)s and party = %(party)s and account = %(account)s
						and delinked = 0) as net_against_self""",
			c,
			as_dict=True,
		)[0]

		# Sign convention is erpnext.accounts.utils.get_payment_ledger_entries()'s own: negative means
		# this voucher ADDS to the open advance (a Supplier "Pay", a Customer "Receive"); positive means
		# it is a refund REDUCING one (a Supplier "Receive", a Customer "Pay"). Negated once here for
		# display, so a genuine advance reads positive like every other amount in this report.
		advance = -flt(totals.voucher_total)
		outstanding = -flt(totals.net_against_self)
		used = advance - outstanding

		if outstanding >= 0.5:
			status = "Open" if used < 0.5 else "Partly"
		elif outstanding <= -0.5:
			# Reducing-direction voucher still sitting entirely against itself: nothing ever reconciled
			# it against the advance it was meant to refund (see the module docstring). Not "Settled" -
			# it must still show under the default "Not Fully Used" filter in execute(), same as any
			# other unresolved row - execute()'s own filter only ever excludes "Settled", so any other
			# literal status value (this one included) already passes it unchanged.
			status = UNMATCHED_LABEL
		else:
			status = "Settled"

		rows_out.append(
			{
				"posting_date": totals.posting_date,
				"voucher_type": c.voucher_type,
				"voucher_no": c.voucher_no,
				"direction": direction_label(c.party_type, totals.voucher_total),
				"party_type": c.party_type,
				"party": c.party,
				"party_name": party_name(c.party_type, c.party),
				"account": c.account,
				"advance": advance,
				"used": used,
				"outstanding": outstanding,
				"status": status,
			}
		)
	return rows_out


def direction_label(party_type, signed_voucher_total):
	"""Human label only - the netting above never reads this. A Customer's advance adds on the
	Receivable side (negative, same convention as a Supplier's Pay on the Payable side); anything else
	for that party type is the reducing/refund direction - see the module docstring for the sign."""
	adding_direction = flt(signed_voucher_total) < 0
	if party_type == "Customer":
		return _("Received") if adding_direction else _("Paid")
	return _("Paid") if adding_direction else _("Received")


def employee_advances(filters):
	"""Employee Advance's own doctype nets a refund within the SAME document (return_amount is a field
	on it, not a separate voucher - see the module docstring) - already correctly net by construction,
	nothing in this function changed from before the fix."""
	if not frappe.db.exists("DocType", "Employee Advance"):
		return []
	rows_out = []
	for row in frappe.get_all(
		"Employee Advance",
		{"company": filters.company, "docstatus": 1, "paid_amount": [">", 0], "posting_date": ["between", [filters.from_date, filters.to_date]]},
		["name", "posting_date", "employee", "employee_name", "advance_account", "paid_amount", "claimed_amount", "return_amount"],
	):
		used = flt(row.claimed_amount) + flt(row.return_amount)
		rows_out.append(
			{
				"posting_date": row.posting_date,
				"voucher_type": "Employee Advance",
				"voucher_no": row.name,
				"direction": _("Paid"),
				"party_type": "Employee",
				"party": row.employee,
				"party_name": row.employee_name or row.employee,
				"account": row.advance_account,
				"advance": flt(row.paid_amount),
				"used": used,
				"outstanding": max(flt(row.paid_amount) - used, 0),
				"status": status_of(flt(row.paid_amount), used),
			}
		)
	return rows_out


def status_of(advance, used):
	outstanding = max(flt(advance) - flt(used), 0)
	return "Settled" if outstanding < 0.5 else "Open" if flt(used) < 0.5 else "Partly"


def party_name(party_type, party):
	field = {"Supplier": "supplier_name", "Customer": "customer_name", "Employee": "employee_name"}.get(party_type)
	return (field and frappe.get_cached_value(party_type, party, field)) or party


def columns():
	# (one screen wide: the party's kind on its hover, the voucher without its "ACC-")
	return [
		{"label": _("Date"), "fieldname": "posting_date", "fieldtype": "Date", "width": 104},
		{"label": _("Voucher Type"), "fieldname": "voucher_type", "fieldtype": "Data", "hidden": 1},
		{"label": _("Voucher"), "fieldname": "voucher_no", "fieldtype": "Dynamic Link", "options": "voucher_type", "width": 160},
		{"label": _("Party Type"), "fieldname": "party_type", "fieldtype": "Data", "hidden": 1},
		{"label": _("Party"), "fieldname": "party", "fieldtype": "Dynamic Link", "options": "party_type", "width": 186},
		{"label": _("Direction"), "fieldname": "direction", "fieldtype": "Data", "width": 90},
		{"label": _("Advance"), "fieldname": "advance", "fieldtype": "Currency", "width": 116},
		{"label": _("Used"), "fieldname": "used", "fieldtype": "Currency", "width": 104},
		{"label": _("Outstanding"), "fieldname": "outstanding", "fieldtype": "Currency", "width": 116},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 170},
		{"label": _("Age"), "fieldname": "days", "fieldtype": "Int", "width": 70},
	]


def summary(rows, company):
	"""Grouped by the ADVANCE's own nature (who it is to/from) - never by a row's own cash direction,
	which was the bug: a Supplier refund (a "Receive", direction "Received") was landing in "Received
	in Advance" alongside genuine Customer advances, instead of reducing what was Paid to that same
	Supplier. A Supplier or Employee advance - and whatever refunds it - only ever belongs under "Paid
	in Advance"; a Customer advance and its refunds only ever under "Received in Advance"."""
	currency = frappe.get_cached_value("Company", company, "default_currency")
	# Signed sum over every row of that party_type (Settled and Refund-Unmatched included): a reconciled
	# refund reduces this toward the account's real GL balance, and so does an unmatched one (its negative
	# outstanding) - leaving either out would make the tile overstate what is genuinely still open.
	paid = sum(row["outstanding"] for row in rows if row["party_type"] in ("Supplier", "Employee"))
	received = sum(row["outstanding"] for row in rows if row["party_type"] == "Customer")
	# An unmatched refund is not itself an open advance waiting to be used - it is already reflected,
	# negatively, in Paid/Received above - so it must not inflate these two counts as well.
	open_rows = [row for row in rows if row["status"] not in ("Settled", UNMATCHED_LABEL)]
	late = sum(1 for row in open_rows if row["days"] > 30)
	return [
		{"value": paid, "label": _("Paid in Advance, Net"), "datatype": "Currency", "currency": currency, "indicator": "Blue"},
		{"value": received, "label": _("Received in Advance, Net"), "datatype": "Currency", "currency": currency, "indicator": "Blue"},
		{"value": len(open_rows), "label": _("Open Advances"), "datatype": "Int"},
		{"value": late, "label": _("Open Over 30 Days"), "datatype": "Int", "indicator": "Red" if late else "Green"},
	]
