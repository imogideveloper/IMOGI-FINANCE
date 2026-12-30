"""Budget Control: ERPNext's own Budget (per Cost Center and expense account, a fiscal year, spread by month)
checked where ERPNext does not: on the Expense Request and the Payment Voucher (Pay), when submitted.

A budget's use is counted as ERPNext counts it, and what is promised but not booked yet on top:
- Actual: the GL entries on its account of its cost center and those under it (ERPNext's get_actual_expense);
- Reserved (`committed` here; v15's Net Reserved): Expense Requests submitted and not invoiced yet (Pending Approval / Approved; a line
  settling an accrual only by what is above it: REQUEST_AMOUNT), Payment Vouchers to
  pay not posted yet, and the unbilled part of submitted Purchase Orders (ERPNext's ordered amount).
Available = Budget - Actual - Reserved. Nothing is stored apart: it is read from the documents themselves, so
it cannot drift from them.

Over budget, the Budget's own action for booked expenses applies (Stop: refused; Warn: told), the annual one
and the accumulated monthly one; the company's Budget exception approver role is warned only, as ERPNext does.
The Additional Budget Request and the Budget Reclass Request change a budget (a revision of it) once approved
(revise()).
"""

import json

import frappe
from frappe import _
from frappe.utils import cint, flt, fmt_money, get_last_day, getdate, nowdate

# the documents whose lines are counted as committed: (doctype, item doctype, account field, date field, filters)
REQUESTS = "Expense Request"
# what a request's line adds to its budget: its net amount less the accrual it settles, whose expense is booked already
# (Actual) and is reversed when it is invoiced (accrual.py)
REQUEST_AMOUNT = "greatest(i.net_amount - if(i.is_accrual = 1 and i.accrual_matching = 'Matched', ifnull(i.accrual_amount, 0), 0), 0)"
VOUCHERS = "Administrative Payment Voucher"


# (as a request's: a voucher's line settling an accrual)
VOUCHER_AMOUNT = "greatest(i.amount - if(i.is_accrual = 1 and i.accrual_matching = 'Matched', ifnull(i.accrual_amount, 0), 0), 0)"


def budgets_for(company, cost_center, account, date):
	"""The submitted budgets on this account of this cost center or a group above it, that hold this date,
	nearest first."""
	if not (company and cost_center and account):
		return []
	if frappe.get_cached_value("Account", account, "root_type") != "Expense":
		return []
	lft, rgt = frappe.get_cached_value("Cost Center", cost_center, ["lft", "rgt"]) or (None, None)
	if lft is None:
		return []
	return frappe.db.sql(
		"""
		select b.name, b.cost_center, b.account, b.budget_amount, b.budget_start_date, b.budget_end_date,
			b.action_if_annual_budget_exceeded as annual_action,
			b.action_if_accumulated_monthly_budget_exceeded as monthly_action, cc.lft, cc.rgt
		from `tabBudget` b join `tabCost Center` cc on cc.name = b.cost_center
		where b.company = %(company)s and b.docstatus = 1 and b.budget_against = 'Cost Center'
			and b.account = %(account)s and %(date)s between b.budget_start_date and b.budget_end_date
			and cc.lft <= %(lft)s and cc.rgt >= %(rgt)s
		order by cc.lft desc
		""",
		{"company": company, "account": account, "date": getdate(date), "lft": lft, "rgt": rgt},
		as_dict=True,
	)


def own_budget(company, cost_center, account, date):
	"""The submitted budget of exactly this cost center and account that holds the date (the one a request
	changes), or None."""
	return frappe.db.get_value(
		"Budget",
		{
			"company": company,
			"budget_against": "Cost Center",
			"cost_center": cost_center,
			"account": account,
			"docstatus": 1,
			"budget_start_date": ["<=", getdate(date)],
			"budget_end_date": [">=", getdate(date)],
		},
		["name", "budget_amount", "budget_start_date", "budget_end_date"],
		as_dict=True,
	)


def usage(budget, exclude=None, until=None):
	"""What a budget has used: {actual, committed} on its account, its cost center and those under it, within
	its dates (actual up to `until` for the monthly check). `exclude`: (doctype, name) left out of committed,
	the document being checked."""
	values = {
		"account": budget.account,
		"lft": budget.lft,
		"rgt": budget.rgt,
		"start": budget.budget_start_date,
		"end": budget.budget_end_date,
		"until": getdate(until) if until else budget.budget_end_date,
		# (never NULL: a comparison with it would leave every document out)
		"ex_doctype": (exclude[0] if exclude else "") or "",
		"ex_name": (exclude[1] if exclude else "") or "",
	}
	under = "select name from `tabCost Center` where lft >= %(lft)s and rgt <= %(rgt)s"
	actual = frappe.db.sql(
		f"""select sum(debit) - sum(credit) from `tabGL Entry`
		where is_cancelled = 0 and docstatus = 1 and account = %(account)s and cost_center in ({under})
			and posting_date between %(start)s and least(%(end)s, %(until)s)""",
		values,
	)[0][0]
	requests = frappe.db.sql(
		f"""select sum({REQUEST_AMOUNT}) from `tabExpense Request Item` i join `tabExpense Request` r on r.name = i.parent
		where r.docstatus = 1 and r.status in ('Pending Approval', 'Approved') and i.expense_account = %(account)s
			and i.cost_center in ({under}) and r.request_date between %(start)s and %(end)s
			and not (%(ex_doctype)s = 'Expense Request' and r.name = %(ex_name)s)""",
		values,
	)[0][0]
	vouchers = frappe.db.sql(
		f"""select sum({VOUCHER_AMOUNT}) from `tabAdministrative Payment Voucher Item` i
			join `tabAdministrative Payment Voucher` v on v.name = i.parent
		where v.docstatus = 1 and v.direction = 'Pay' and v.status in ('Pending Approval', 'Approved')
			and i.account = %(account)s and i.cost_center in ({under}) and v.posting_date between %(start)s and %(end)s
			and not (%(ex_doctype)s = 'Administrative Payment Voucher' and v.name = %(ex_name)s)""",
		values,
	)[0][0]
	orders = frappe.db.sql(
		f"""select sum(i.amount - i.billed_amt) from `tabPurchase Order Item` i join `tabPurchase Order` o on o.name = i.parent
		where o.docstatus = 1 and o.status != 'Closed' and i.amount > i.billed_amt and i.expense_account = %(account)s
			and i.cost_center in ({under}) and o.transaction_date between %(start)s and %(end)s""",
		values,
	)[0][0]
	return frappe._dict(
		actual=flt(actual),
		requests=flt(requests),
		vouchers=flt(vouchers),
		orders=flt(orders),
		committed=flt(requests) + flt(vouchers) + flt(orders),
	)


def to_date_amount(budget, date):
	"""The budget up to the end of the date's period (its distribution, ERPNext's accumulated monthly budget)."""
	from erpnext.accounts.doctype.budget.budget import get_accumulated_monthly_budget

	return get_accumulated_monthly_budget(budget.name, date)


MOVEMENTS = ("reservation", "consumption", "reversal", "release")


def movements(budget, from_date, to_date):
	"""v15's ledger columns for a period, read from the documents' own dates (nothing posted apart), on the
	budget's account, its cost center and those under it:

	- Reservation (+): requests / vouchers to pay / orders made on their date (an Expense Request's request date,
	  a Payment Voucher's posting date, a Purchase Order's transaction date);
	- Consumption (-): booked against them: each Purchase Invoice of an Expense Request or Purchase Order on its
	  posting date (cancelled ones too: they were booked then), a Payment Voucher when posted;
	- Reversal (+): those Purchase Invoices cancelled, on the day they were;
	- Release (-): requests / vouchers rejected (their rejection date) or cancelled before being booked, orders
	  cancelled or closed with an unbilled part (the day they were).

	Reservation - Consumption + Reversal - Release up to a date is what was reserved on it (reserved_on).
	A cancellation's day is the document's last change, as Frappe keeps it."""
	under = "select name from `tabCost Center` where lft >= %(lft)s and rgt <= %(rgt)s"
	values = {
		"account": budget.account,
		"lft": budget.lft,
		"rgt": budget.rgt,
		"start": budget.budget_start_date,
		"end": budget.budget_end_date,
		"from": getdate(from_date),
		"to": getdate(to_date),
	}
	request_lines = f"""from `tabExpense Request Item` i join `tabExpense Request` r on r.name = i.parent
		where r.docstatus in (1, 2) and i.expense_account = %(account)s and i.cost_center in ({under})
			and r.request_date between %(start)s and %(end)s"""
	voucher_lines = f"""from `tabAdministrative Payment Voucher Item` i join `tabAdministrative Payment Voucher` v on v.name = i.parent
		where v.docstatus in (1, 2) and v.direction = 'Pay' and i.account = %(account)s and i.cost_center in ({under})
			and v.posting_date between %(start)s and %(end)s"""
	order_lines = f"""from `tabPurchase Order Item` i join `tabPurchase Order` o on o.name = i.parent
		where o.docstatus in (1, 2) and i.expense_account = %(account)s and i.cost_center in ({under})
			and o.transaction_date between %(start)s and %(end)s"""
	# an order's lines with the invoice lines billing them
	order_invoices = order_lines.replace(
		"from `tabPurchase Order Item` i",
		"from `tabPurchase Order Item` i join `tabPurchase Invoice Item` pii on pii.po_detail = i.name join `tabPurchase Invoice` pi on pi.name = pii.parent",
	)
	in_period = "between %(from)s and %(to)s"

	def total(query):
		return flt(frappe.db.sql(query, values)[0][0])

	reservation = (
		total(f"select sum({REQUEST_AMOUNT}) {request_lines} and r.request_date {in_period}")
		+ total(f"select sum({VOUCHER_AMOUNT}) {voucher_lines} and v.posting_date {in_period}")
		+ total(f"select sum(i.amount) {order_lines} and o.transaction_date {in_period}")
	)
	consumption = (
		# each invoice of a request booked its lines once (a cancelled one too, then reversed)
		total(
			f"""select sum({REQUEST_AMOUNT} * (select count(*) from `tabPurchase Invoice` pi where pi.expense_request = r.name
				and pi.docstatus in (1, 2) and pi.posting_date {in_period})) {request_lines}"""
		)
		+ total(f"select sum({VOUCHER_AMOUNT}) {voucher_lines} and v.journal_entry is not null and date(v.posted_on) {in_period}")
		+ total(
			f"""select sum(pii.amount) {order_invoices}
			and pi.docstatus in (1, 2) and pi.posting_date {in_period}"""
		)
	)
	reversal = (
		total(
			f"""select sum({REQUEST_AMOUNT} * (select count(*) from `tabPurchase Invoice` pi where pi.expense_request = r.name
				and pi.docstatus = 2 and date(pi.modified) {in_period})) {request_lines}"""
		)
		+ total(
			f"""select sum(pii.amount) {order_invoices}
			and pi.docstatus = 2 and date(pi.modified) {in_period}"""
		)
	)
	release = (
		total(
			f"""select sum({REQUEST_AMOUNT}) {request_lines} and (
				(r.rejected_on is not null and date(r.rejected_on) {in_period})
				or (r.rejected_on is null and r.docstatus = 2 and date(r.modified) {in_period}))"""
		)
		+ total(
			f"""select sum({VOUCHER_AMOUNT}) {voucher_lines} and (
				(v.rejected_on is not null and date(v.rejected_on) {in_period})
				or (v.rejected_on is null and v.docstatus = 2 and v.journal_entry is null and date(v.modified) {in_period}))"""
		)
		+ total(
			f"""select sum(case when o.docstatus = 2 then i.amount else i.amount - i.billed_amt end) {order_lines}
			and (o.docstatus = 2 or (o.status = 'Closed' and i.amount > i.billed_amt)) and date(o.modified) {in_period}"""
		)
	)
	return frappe._dict(reservation=reservation, consumption=consumption, reversal=reversal, release=release)


def reserved_on(budget, date):
	"""What a budget had reserved on a date (its movements from its start up to it)."""
	moved = movements(budget, budget.budget_start_date, date)
	return moved.reservation - moved.consumption + moved.reversal - moved.release


def lines_of(doc):
	"""{(account, cost center): amount} of a document's lines that may use a budget."""
	lines = {}
	if doc.doctype == REQUESTS:
		for row in doc.get("items") or []:
			key = (row.expense_account, row.cost_center)
			net = flt(row.net_amount or (flt(row.amount) - flt(row.discount_amount)))
			lines[key] = lines.get(key, 0) + max(net - accrued_of(row), 0)
	elif doc.doctype == "Internal Charge":
		# (the cost centers charged: their budgets take it)
		for row in doc.get("lines") or []:
			key = (row.expense_account, row.target_cost_center)
			lines[key] = lines.get(key, 0) + flt(row.amount)
	elif doc.doctype == VOUCHERS and doc.get("direction") == "Pay":
		for row in doc.get("items") or []:
			key = (row.account, row.cost_center)
			lines[key] = lines.get(key, 0) + max(flt(row.amount) - accrued_of(row), 0)
	return {key: amount for key, amount in lines.items() if all(key) and amount}


def accrued_of(row):
	"""The accrual a line settles, in the budget already (as REQUEST_AMOUNT)."""
	return flt(row.get("accrual_amount")) if cint(row.get("is_accrual")) and row.get("accrual_matching") == "Matched" else 0


def date_of(doc):
	return doc.get("request_date") or doc.get("posting_date") or nowdate()


def status(doc):
	"""Each line's budget for the document: account, cost center, the budget's cost center, its amount (annual
	and to date), actual, committed (other documents), this document, remaining, and whether it goes over (none:
	no budget)."""
	date = date_of(doc)
	exclude = (doc.doctype, doc.name) if doc.name and not doc.is_new() else None
	rows = []
	for (account, cost_center), amount in lines_of(doc).items():
		budgets = budgets_for(doc.company, cost_center, account, date)
		if not budgets:
			rows.append({"account": account, "cost_center": cost_center, "this": amount, "budget": None})
			continue
		for budget in budgets:
			used = usage(budget, exclude)
			remaining = flt(budget.budget_amount) - used.actual - used.committed - amount
			to_date = to_date_amount(budget, date)
			used_to_date = usage(budget, exclude, until=get_last_day(date))
			remaining_to_date = to_date - used_to_date.actual - used_to_date.committed - amount
			rows.append(
				{
					"account": account,
					"cost_center": cost_center,
					"budget": budget.name,
					"budget_cost_center": budget.cost_center,
					"budget_amount": flt(budget.budget_amount),
					"to_date": to_date,
					"actual": used.actual,
					"committed": used.committed,
					"this": amount,
					"remaining": remaining,
					"remaining_to_date": remaining_to_date,
					"annual_action": budget.annual_action or "",
					"monthly_action": budget.monthly_action or "",
					"over": remaining < 0,
					"over_to_date": remaining_to_date < 0,
				}
			)
	return rows


def check(doc, method=None):
	"""On submit: each line within its budget(s), annual and to date; over one, its action (Stop: refused,
	Warn: told)."""
	from imogi_finance.imogi_finance.doctype.budget_control_settings.budget_control_settings import is_checked

	# (turned off for its kind in Budget Control Settings)
	if not is_checked(doc.doctype):
		return
	rows = [row for row in status(doc) if row.get("budget")]
	if not rows:
		return
	exception_role = frappe.get_cached_value("Company", doc.company, "exception_budget_approver_role")
	excepted = exception_role and exception_role in frappe.get_roles()
	currency = frappe.get_cached_value("Company", doc.company, "default_currency")
	stops, warnings = [], []
	for row in rows:
		for over, action, label, amount, remaining in (
			(row["over"], row["annual_action"], _("Annual"), row["budget_amount"], row["remaining"]),
			(row["over_to_date"], row["monthly_action"], _("To-date (monthly)"), row["to_date"], row["remaining_to_date"]),
		):
			if not over or action not in ("Stop", "Warn"):
				continue
			message = _("{0} budget of {1} for {2} is {3}: over by {4}.").format(
				label,
				frappe.bold(short(row["budget_cost_center"])),
				frappe.bold(row["account"]),
				fmt_money(amount, currency=currency),
				frappe.bold(fmt_money(-remaining, currency=currency)),
			)
			if action == "Stop" and excepted:
				# (Company's Exception Budget Approver Role, as ERPNext's own check: a Stop told only)
				message += " " + _("Stop passed: role {0}.").format(frappe.bold(_(exception_role)))
			(stops if action == "Stop" and not excepted else warnings).append(message)
	if stops:
		frappe.throw("<br>".join(stops + warnings), title=_("Budget Exceeded"))
	if warnings:
		frappe.msgprint("<br>".join(warnings), title=_("Budget Exceeded"), indicator="orange")


def short(name):
	return (name or "").rsplit(" - ", 1)[0]


@frappe.whitelist()
def get_status(doc: str | dict) -> list:
	"""For the form's Budget tab: status() of the document as it is on the screen (saved or not)."""
	doc = frappe.get_doc(json.loads(doc) if isinstance(doc, str) else doc)
	if doc.doctype not in (REQUESTS, VOUCHERS):
		frappe.throw(_("No budget check for {0}.").format(doc.doctype))
	doc.check_permission("read") if not doc.is_new() else frappe.has_permission(doc.doctype, "create", throw=True)
	from imogi_finance.imogi_finance.doctype.budget_control_settings.budget_control_settings import is_checked

	rows = status(doc)
	# not checked on submit (Budget Control Settings): the tab says so
	if not is_checked(doc.doctype):
		for row in rows:
			row["check_off"] = 1
	# the user's Stop told only (Company's Exception Budget Approver Role): the tab says so
	exception_role = frappe.get_cached_value("Company", doc.company, "exception_budget_approver_role")
	if exception_role and exception_role in frappe.get_roles():
		for row in rows:
			row["exception_role"] = exception_role
	return rows


def position(company, cost_center, account, date=None):
	"""A budget's position for a request: the budget of exactly this cost center and account (the one a request
	changes), its amount, used (actual + committed) and remaining; {} without one."""
	if not (company and cost_center and account):
		return {}
	date = date or nowdate()
	budget = own_budget(company, cost_center, account, date)
	if not budget:
		return {}
	full = next((b for b in budgets_for(company, cost_center, account, date) if b.name == budget.name), None)
	used = usage(full) if full else frappe._dict(actual=0, committed=0)
	return {
		"budget": budget.name,
		"budget_amount": flt(budget.budget_amount),
		"used": used.actual + used.committed,
		"remaining": flt(budget.budget_amount) - used.actual - used.committed,
	}


@frappe.whitelist()
def get_position(company: str, cost_center: str, account: str, date: str | None = None) -> dict:
	"""position() for a request form."""
	if not any(frappe.has_permission(doctype, "read") for doctype in ("Additional Budget Request", "Budget Reclass Request", "Budget")):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	return position(company, cost_center, account, date)


@frappe.whitelist()
def get_budget_info(name: str) -> dict:
	"""For the Budget form: its use now (actual, reserved, available, committed %, status as the dashboard's)
	and its revisions: the budget it revises and the request that did it, or (cancelled) the one revising it."""
	frappe.has_permission("Budget", "read", name, throw=True)
	budget = frappe.db.sql(
		"""select b.name, b.cost_center, b.account, b.budget_amount, b.budget_start_date, b.budget_end_date, b.docstatus,
			b.revision_of, cc.lft, cc.rgt
		from `tabBudget` b join `tabCost Center` cc on cc.name = b.cost_center where b.name = %s""",
		name,
		as_dict=True,
	)
	if not budget:
		return {}
	budget = budget[0]
	used = usage(budget)
	amount = flt(budget.budget_amount)
	committed = flt((used.actual + used.committed) / amount * 100, 1) if amount else 0
	available = amount - used.actual - used.committed
	status = (
		"Over Budget" if available < 0 else "Critical" if committed > 90 else "Warning" if committed > 75
		else "In Use" if used.actual or used.committed else "Unused"
	)
	# the request that made this revision (its revised budget field names it)
	source = None
	for doctype, fields in (("Additional Budget Request", ("revised_budget",)), ("Budget Reclass Request", ("from_revised_budget", "to_revised_budget"))):
		for field in fields:
			found = frappe.db.get_value(doctype, {field: name, "docstatus": 1}, "name")
			if found:
				source = {"doctype": doctype, "name": found}
	return {
		"budget_amount": amount,
		"actual": used.actual,
		"reserved": used.committed,
		"available": available,
		"committed_percent": committed,
		"status": status,
		"revision_of": budget.revision_of,
		"revised_by": source,
		"revised_into": frappe.db.get_value("Budget", {"revision_of": name, "docstatus": ["<", 2]}, "name") if budget.docstatus == 2 else None,
	}


def revise(company, cost_center, account, date, delta, source):
	"""Change a budget by `delta` (a revision: ERPNext's own way, the old one cancelled, the new one submitted
	with the new amount, its distribution in the same proportion); none for a positive delta: a new budget for
	the fiscal year, spread evenly by month; taken down to zero: cancelled (none, as before). The budget's name
	returned (None when cancelled). `source`: the request, said on it."""
	from erpnext.accounts.utils import get_fiscal_year

	budget = own_budget(company, cost_center, account, date)
	if not budget:
		if delta <= 0:
			frappe.throw(
				_("{0} has no budget for {1} to take from.").format(frappe.bold(short(cost_center)), frappe.bold(account)),
				title=_("No Budget"),
			)
		fiscal_year = get_fiscal_year(date, company=company)[0]
		new = frappe.get_doc(
			{
				"doctype": "Budget",
				"company": company,
				"budget_against": "Cost Center",
				"cost_center": cost_center,
				"account": account,
				"from_fiscal_year": fiscal_year,
				"to_fiscal_year": fiscal_year,
				"budget_amount": flt(delta),
				"distribute_equally": 1,
				"distribution_frequency": "Monthly",
				"applicable_on_booking_actual_expenses": 1,
				"action_if_annual_budget_exceeded": "Warn",
				"action_if_accumulated_monthly_budget_exceeded": "Warn",
			}
		)
	else:
		old = frappe.get_doc("Budget", budget.name)
		old.flags.ignore_permissions = True
		old.flags.ignore_links = True
		old.cancel()
		amount = flt(old.budget_amount) + flt(delta)
		if amount < 0:
			frappe.throw(_("Budget {0} would go below zero.").format(frappe.bold(old.name)))
		if not amount:
			# nothing left (a budget a request made, taken back): no budget, as before it
			old.add_comment("Info", _("Cancelled by {0} {1}").format(_(source.doctype), source.name))
			return None
		new = frappe.copy_doc(old)
		new.docstatus = 0
		new.revision_of = old.name
		new.budget_amount = amount
		# a revision keeps its distribution (ERPNext does not spread it again): the same proportion of the new amount
		if not new.distribute_equally:
			for row in new.budget_distribution:
				row.amount = flt(flt(row.percent) / 100 * new.budget_amount, 3)
	new.flags.ignore_permissions = True
	new.flags.imf_budget_source = source.doctype
	new.insert()
	new.submit()
	new.add_comment("Info", _("{0} {1}: {2}").format(_(source.doctype), source.name, fmt_money(delta, currency=frappe.get_cached_value("Company", company, "default_currency"))))
	return new.name


def guard_new_budget(doc, method=None):
	"""(Budget before_insert) A cost center's budget comes from a Budget Plan (submitted) or an approved Additional
	Budget / Budget Reclass Request (its revision): not made, duplicated or revised by hand on the Budget form."""
	if doc.budget_against != "Cost Center" or doc.flags.imf_budget_source or frappe.flags.in_migrate or frappe.flags.in_install:
		return
	frappe.throw(
		_("A cost center's budget is made by a Budget Plan, and changed by an Additional Budget or Budget Reclass Request."),
		title=_("Use a Budget Plan"),
	)
