# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""Deferred Expense: an expense paid in advance (a year's rent, insurance, permits) booked to its prepaid account
(Deferred Expense Settings: one per kind) and moved to the expense month by month.

- On a Purchase Invoice (made from an Expense Request's deferred line, or ticked on the invoice): by ERPNext's own
  Process Deferred Accounting (Purchase Invoice Item: Enable Deferred Expense, its service start and end).
- On a Payment Voucher (paid without an invoice: PBB, permits, insurance paid directly): its deferred lines posted
  to their prepaid account, each month's share expensed by a Journal Entry of its own (book_voucher_months: every
  month by the scheduler, or at once from the tracker), its rows tagged with the voucher's line (deferred_row).

The tracker: each deferred line of a submitted Purchase Invoice, what was expensed of it by a date (the ledger's
moves out of its prepaid account, booked on the invoice or by journal, as ERPNext counts them) and what is left."""

import frappe
from frappe import _
from frappe.utils import add_days, add_months, cint, flt, get_first_day, get_last_day, getdate, today

from imogi_finance.imogi_finance.doctype.deferred_expense_settings.deferred_expense_settings import deferrable


def set_prepaid_accounts(invoice, method=None):
	"""A Purchase Invoice's deferred lines (a draft's): each its prepaid account (its expense account's, Deferred
	Expense Settings, unless chosen); the start and months of its Deferred Expense section (the first of the invoice's
	month and the first line's account's default, or a line's own dates when it has them) on each, with its end."""
	if invoice.docstatus != 0:
		return
	deferred = [row for row in invoice.get("items") or [] if row.get("enable_deferred_expense")]
	if not deferred:
		invoice.deferred_start_date, invoice.deferred_periods = None, 0
		return
	for row in deferred:
		deferral = deferrable(row.expense_account) if row.expense_account else None
		if deferral and not row.get("deferred_expense_account"):
			row.deferred_expense_account = deferral.prepaid_account
		if not cint(invoice.get("deferred_periods")):
			if row.get("service_start_date") and row.get("service_end_date"):
				invoice.deferred_start_date = invoice.get("deferred_start_date") or row.service_start_date
				invoice.deferred_periods = months_between(row.service_start_date, row.service_end_date)
			elif deferral:
				invoice.deferred_periods = deferral.default_periods
	invoice.deferred_start_date = invoice.get("deferred_start_date") or get_first_day(invoice.posting_date)
	invoice.deferred_periods = cint(invoice.get("deferred_periods")) or 12
	end = add_days(add_months(getdate(invoice.deferred_start_date), invoice.deferred_periods), -1)
	for row in deferred:
		row.service_start_date, row.service_end_date = invoice.deferred_start_date, end


def months_between(start, end):
	"""Whole months from a start to an end, as a request's deferral sets them (an end the day before a month's
	start date: Jan 1 – Dec 31 and Oct 15 – Oct 14 are 12); a part month counted as one."""
	start, end = getdate(start), getdate(end)
	months = (end.year - start.year) * 12 + end.month - start.month
	if getdate(add_days(add_months(start, months), -1)) < end:
		months += 1
	return months


def invoice_rows(company, as_of, prepaid_account=None):
	"""Each deferred line: its invoice, request, supplier, accounts, period; its total, what was expensed of it
	by the date, what is left."""
	conditions = ["pi.company = %(company)s", "pi.docstatus = 1", "pi.is_return = 0", "item.enable_deferred_expense = 1"]
	if prepaid_account:
		conditions.append("item.deferred_expense_account = %(prepaid_account)s")
	lines = frappe.db.sql(
		f"""select pi.name as invoice, pi.expense_request, pi.supplier, pi.supplier_name, pi.posting_date,
			item.name as detail, item.description, item.item_name, item.expense_account, item.deferred_expense_account as prepaid_account,
			item.cost_center, item.service_start_date, item.service_end_date, item.base_net_amount as total
		from `tabPurchase Invoice Item` item join `tabPurchase Invoice` pi on pi.name = item.parent
		where {" and ".join(conditions)}
		order by item.service_start_date, pi.name, item.idx""",
		{"company": company, "prepaid_account": prepaid_account},
		as_dict=True,
	)
	if not lines:
		return []
	details = [line.detail for line in lines]
	# moved out of each line's prepaid account (credits to it), by the date: on the invoice itself (ERPNext's
	# deferred booking as GL) or by a journal referring to its line
	prepaid_of = {line.detail: line.prepaid_account for line in lines}
	expensed = {}
	for detail, account, amount in frappe.db.sql(
		"""select voucher_detail_no, account, sum(credit) from `tabGL Entry`
		where is_cancelled = 0 and voucher_type = 'Purchase Invoice' and voucher_detail_no in %(details)s
			and posting_date <= %(as_of)s
		group by voucher_detail_no, account""",
		{"details": details, "as_of": as_of},
	):
		if account == prepaid_of.get(detail):
			expensed[detail] = flt(expensed.get(detail)) + flt(amount)
	for detail, account, amount in frappe.db.sql(
		"""select jea.reference_detail_no, jea.account, sum(jea.credit) from `tabJournal Entry Account` jea
		join `tabJournal Entry` je on je.name = jea.parent
		where je.docstatus = 1 and je.posting_date <= %(as_of)s and jea.reference_type = 'Purchase Invoice'
			and jea.reference_detail_no in %(details)s
		group by jea.reference_detail_no, jea.account""",
		{"details": details, "as_of": as_of},
	):
		if account == prepaid_of.get(detail):
			expensed[detail] = flt(expensed.get(detail)) + flt(amount)
	rows = []
	for line in lines:
		done = flt(expensed.get(line.detail))
		months = months_between(line.service_start_date, line.service_end_date)
		left = flt(line.total) - done
		status = "Completed" if left <= 0.5 else "Running" if done else "Not Started"
		rows.append(
			{
				**line,
				"voucher_type": "Purchase Invoice",
				"description": line.description or line.item_name,
				"months": months,
				"months_done": min(months, round(done / flt(line.total) * months)) if flt(line.total) else 0,
				"expensed": done,
				"remaining": max(left, 0),
				"status": status,
			}
		)
	return rows


def voucher_lines(company=None, prepaid_account=None, name=None):
	"""Each deferred line of a posted Payment Voucher: its voucher, party, accounts, amount and schedule."""
	conditions = ["v.docstatus = 1", "v.status = 'Posted'", "item.is_deferred = 1"]
	if company:
		conditions.append("v.company = %(company)s")
	if prepaid_account:
		conditions.append("item.prepaid_account = %(prepaid_account)s")
	if name:
		conditions.append("v.name = %(name)s")
	return frappe.db.sql(
		f"""select v.name as invoice, v.company, v.party_name as supplier_name, v.party as supplier, v.posting_date, v.reason,
			v.deferred_start_date as service_start_date, v.deferred_periods as months, item.name as detail, item.idx,
			item.description, item.account as expense_account, item.prepaid_account, item.cost_center, item.amount as total
		from `tabAdministrative Payment Voucher Item` item join `tabAdministrative Payment Voucher` v on v.name = item.parent
		where {" and ".join(conditions)}
		order by v.deferred_start_date, v.name, item.idx""",
		{"company": company, "prepaid_account": prepaid_account, "name": name},
		as_dict=True,
	)


def voucher_expensed(details, as_of=None):
	"""{line: (months booked, amount expensed)} of payment voucher lines, by a date (all when none)."""
	if not details:
		return {}
	rows = frappe.db.sql(
		f"""select jea.deferred_row, count(distinct je.name), sum(jea.debit)
		from `tabJournal Entry Account` jea join `tabJournal Entry` je on je.name = jea.parent
		where je.docstatus = 1 and jea.deferred_row in %(details)s and jea.debit > 0
			{"and je.posting_date <= %(as_of)s" if as_of else ""}
		group by jea.deferred_row""",
		{"details": details, "as_of": as_of},
	)
	return {detail: (cint(months), flt(amount)) for detail, months, amount in rows}


def voucher_rows(company, as_of, prepaid_account=None):
	lines = voucher_lines(company, prepaid_account)
	expensed = voucher_expensed([line.detail for line in lines], as_of)
	rows = []
	for line in lines:
		months = cint(line.months)
		done = expensed.get(line.detail, (0, 0))[1]
		left = flt(line.total) - done
		rows.append(
			{
				**line,
				"voucher_type": "Administrative Payment Voucher",
				"description": line.description or line.reason,
				"service_end_date": add_days(add_months(getdate(line.service_start_date), months), -1),
				"months": months,
				"months_done": expensed.get(line.detail, (0, 0))[0],
				"expensed": done,
				"remaining": max(left, 0),
				"status": "Completed" if left <= 0.5 else "Running" if done else "Not Started",
			}
		)
	return rows


def tracker_rows(company, as_of, prepaid_account=None):
	"""Every deferred line, of Purchase Invoices and of Payment Vouchers, by its start."""
	rows = invoice_rows(company, as_of, prepaid_account) + voucher_rows(company, as_of, prepaid_account)
	return sorted(rows, key=lambda row: (getdate(row["service_start_date"]), row["invoice"]))


def deferred_posting_date(month_start):
	"""The date a deferred month's Journal Entry is posted on: Deferred Expense Settings' own Posting Day
	(a Date - only its day of the month is used, whatever month/year was picked doesn't matter; clamped to
	the month's real last day, for a short month like February), or the month's last day itself when Posting
	Day is blank (the original, only behaviour before it existed)."""
	from imogi_finance.imogi_finance.doctype.deferred_expense_settings.deferred_expense_settings import posting_day_of_month

	day = posting_day_of_month()
	last_day = get_last_day(month_start)
	return last_day if not day else last_day.replace(day=min(day, last_day.day))


def book_voucher_months(upto=None, name=None):
	"""Each month of a posted Payment Voucher's deferred lines that has ended by a date (today: the months before
	this one) and is not booked yet: its share (the last month the rest) moved from the prepaid account to the
	expense by a Journal Entry dated the month's last day. One that cannot be booked (a locked month) is logged and
	left for the next run. The Journal Entries made."""
	upto = getdate(upto or today())
	lines = voucher_lines(name=name)
	booked = voucher_expensed([line.detail for line in lines])
	made = []
	for line in lines:
		months = cint(line.months)
		count, done = booked.get(line.detail, (0, 0))
		share = flt(flt(line.total) / months, 2) if months else 0
		while count < months:
			month_end = deferred_posting_date(add_months(getdate(line.service_start_date), count))
			if month_end > upto:
				break
			amount = flt(flt(line.total) - done, 2) if count == months - 1 else share
			try:
				journal = frappe.get_doc(
					{
						"doctype": "Journal Entry",
						"voucher_type": "Journal Entry",
						"company": line.company,
						"posting_date": month_end,
						"deferred_voucher": line.invoice,
						"user_remark": _("{0} {1}/{2}: {3} ({4})").format(
							_("Deferred Expense"), count + 1, months, line.description or line.reason or "", line.invoice
						),
						"accounts": [
							{"account": line.expense_account, "cost_center": line.cost_center, "debit_in_account_currency": amount, "deferred_row": line.detail},
							{"account": line.prepaid_account, "cost_center": line.cost_center, "credit_in_account_currency": amount, "deferred_row": line.detail},
						],
					}
				)
				journal.flags.ignore_permissions = True
				journal.insert()
				journal.submit()
			except Exception:
				frappe.db.rollback()
				frappe.log_error(title=_("Deferred Expense: {0} month {1} not booked").format(line.invoice, count + 1))
				break
			frappe.db.commit()
			made.append(journal.name)
			count, done = count + 1, done + amount
	return made


def book_due_months():
	"""The scheduler's monthly run (the months ended before today)."""
	book_voucher_months()


@frappe.whitelist()
def book_due_months_now() -> list:
	"""From the tracker: the months ended by today booked at once (instead of waiting for the monthly run)."""
	frappe.only_for(("Accounts Manager", "System Manager"))
	return book_voucher_months()


def cancel_voucher_months(name):
	"""A Payment Voucher cancelled: its months expensed cancelled with it."""
	for journal in frappe.get_all("Journal Entry", {"deferred_voucher": name, "docstatus": 1}, pluck="name"):
		doc = frappe.get_doc("Journal Entry", journal)
		doc.flags.ignore_permissions = True
		doc.flags.ignore_links = True
		doc.cancel()


@frappe.whitelist()
def get_booked(doctype: str, name: str) -> dict:
	"""The months of a document's deferred lines expensed so far, from the ledger: {its line: [{month (YYYY-MM),
	posting date, amount, the Journal Entry (none: booked on the invoice itself, the invoice then)}]}. An Expense Request's: its
	(submitted) Purchase Invoice's, line by line."""
	frappe.has_permission(doctype, "read", doc=name, throw=True)
	if doctype == "Expense Request":
		invoice = frappe.db.get_value("Purchase Invoice", {"expense_request": name, "docstatus": 1}, "name")
		if not invoice:
			return {}
		own = frappe.get_all("Expense Request Item", {"parent": name, "is_deferred": 1}, ["name", "idx"], order_by="idx")
		lines = frappe.get_all("Purchase Invoice Item", {"parent": invoice, "enable_deferred_expense": 1}, ["name", "idx"], order_by="idx")
		booked = get_booked("Purchase Invoice", invoice)
		# (the invoice's deferred lines are the request's, in their order)
		return {row.name: booked.get(line.name, []) for row, line in zip(own, lines)}
	booked = {}

	def add(detail, posting_date, amount, journal=None, voucher=None):
		date = getdate(posting_date)
		booked.setdefault(detail, []).append(
			{"month": date.strftime("%Y-%m"), "posting_date": date, "amount": flt(amount), "journal": journal, "voucher": voucher}
		)

	if doctype == "Purchase Invoice":
		prepaid = dict(frappe.get_all("Purchase Invoice Item", {"parent": name, "enable_deferred_expense": 1}, ["name", "deferred_expense_account"], as_list=True))
		if not prepaid:
			return {}
		for detail, account, posting_date, amount in frappe.db.sql(
			"""select voucher_detail_no, account, posting_date, sum(credit) from `tabGL Entry`
			where voucher_type = 'Purchase Invoice' and voucher_no = %s and is_cancelled = 0 and credit > 0
				and voucher_detail_no in %s
			group by voucher_detail_no, account, posting_date""",
			(name, list(prepaid)),
		):
			if account == prepaid.get(detail):
				# (booked on the invoice itself: its General Ledger shows it)
				add(detail, posting_date, amount, voucher=name)
		for detail, account, posting_date, amount, journal in frappe.db.sql(
			"""select jea.reference_detail_no, jea.account, je.posting_date, sum(jea.credit), je.name
			from `tabJournal Entry Account` jea join `tabJournal Entry` je on je.name = jea.parent
			where je.docstatus = 1 and jea.reference_type = 'Purchase Invoice' and jea.reference_name = %s and jea.credit > 0
			group by jea.reference_detail_no, jea.account, je.name""",
			(name,),
		):
			if account == prepaid.get(detail):
				add(detail, posting_date, amount, journal)
	elif doctype == "Administrative Payment Voucher":
		prepaid = dict(frappe.get_all("Administrative Payment Voucher Item", {"parent": name, "is_deferred": 1}, ["name", "prepaid_account"], as_list=True))
		if not prepaid:
			return {}
		for detail, account, posting_date, amount, journal in frappe.db.sql(
			"""select jea.deferred_row, jea.account, je.posting_date, sum(jea.credit), je.name
			from `tabJournal Entry Account` jea join `tabJournal Entry` je on je.name = jea.parent
			where je.docstatus = 1 and jea.deferred_row in %s and jea.credit > 0
			group by jea.deferred_row, jea.account, je.name""",
			(list(prepaid),),
		):
			if account == prepaid.get(detail):
				add(detail, posting_date, amount, journal)
	for months in booked.values():
		months.sort(key=lambda entry: entry["posting_date"])
	return booked
