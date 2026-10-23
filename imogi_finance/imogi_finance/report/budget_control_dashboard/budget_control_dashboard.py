# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""Budget Control Dashboard: each ERPNext Budget of the fiscal year (per Cost Center and expense account), in
the v15 dashboard's terms, read live from the documents (budget_control) instead of a ledger of its own:

- Allocated: the budget as first set (before the requests below);
- Supplement: added by approved Additional Budget Requests; Reclass: moved in less moved out by approved Budget
  Reclass Requests (both already in the ERPNext Budget, revised);
- Actual (GL): booked;
- Reserved: Expense Requests / Payment Vouchers submitted, not invoiced / posted yet, and unbilled Purchase
  Orders (v15's Net Reserved: reserved on approval, consumed by the invoice, back on its cancellation - here
  the documents' own status moves the amount between Reserved and Actual, nothing to post);
- Available = Allocated + Supplement + Reclass - Actual - Reserved;
- the Status by Committed % = (Actual + Reserved) / the budget, as v15's, the percentage beside it;
- when asked, v15's movements of the period (budget_control.movements: Reservation, Consumption, Reversal,
  Release) from the documents' own dates; the position (Actual, Reserved, Available) on the To Date.

Cost centers with their budgets (one per expense account) under them; the totals in the summary cards."""

import frappe
from frappe import _
from frappe.utils import flt, fmt_money, getdate, nowdate

from imogi_finance import budget_control


def execute(filters=None):
	filters = frappe._dict(filters or {})
	rows = get_rows(filters)
	return columns(filters), rows, message(), None, summary(rows, filters)


VIEWS = ("Position", "Movements", "Budget Changes")


def view_of(filters):
	return filters.get("view") if filters.get("view") in VIEWS else "Position"


def columns(filters):
	"""One view at a time, each as wide as a laptop screen (no scrolling sideways): the position (default),
	v15's movements of the period (From - To) or the budget's changes. Whole amounts without the currency (said
	in the summary, formatted by the report's js)."""
	money = {"fieldtype": "Float", "width": 118}
	label = {"fieldname": "label", "label": _("Cost Center / Expense Account"), "fieldtype": "Data", "width": 315}
	view = view_of(filters)
	if view == "Movements":
		# (their headers longer than the amounts: each as wide as its header)
		return [
			label,
			{"fieldname": "reservation", "label": _("Reservation (+)"), **money, "width": 138},
			{"fieldname": "consumption", "label": _("Consumption (−)"), **money, "width": 152},
			{"fieldname": "reversal", "label": _("Reversal (+)"), **money, "width": 124},
			{"fieldname": "release", "label": _("Release (−)"), **money, "width": 122},
			{"fieldname": "reserved", "label": _("Reserved"), **money},
		]
	if view == "Budget Changes":
		return [
			label,
			{"fieldname": "allocated", "label": _("Allocated"), **money},
			{"fieldname": "supplement", "label": _("Supplement"), **money},
			{"fieldname": "reclass", "label": _("Reclass"), **money},
			{"fieldname": "budget", "label": _("Total Budget"), **money},
			{"fieldname": "to_date", "label": _("Budget YTD"), **money},
		]
	return [
		label,
		{"fieldname": "allocated", "label": _("Allocated"), **money},
		{"fieldname": "actual", "label": _("Actual (GL)"), **money},
		{"fieldname": "reserved", "label": _("Reserved"), **money},
		{"fieldname": "available", "label": _("Available"), **money},
		# the Status with its Committed % (v15's two columns in one: the table fits a laptop)
		{"fieldname": "status", "label": _("Status"), "fieldtype": "Data", "width": 178},
	]


AMOUNTS = ("allocated", "supplement", "reclass", "budget", "to_date", "reservation", "consumption", "reversal", "release", "actual", "reserved", "available")


def set_status(row):
	"""Committed % and the Status, as v15's: Over Budget (nothing available), Critical (above 90%), Warning
	(above 75%), In Use, Unused."""
	budget = flt(row["budget"])
	used = flt(row["actual"]) + flt(row["reserved"])
	row["committed_percent"] = flt(used / budget * 100, 1) if budget else 0
	if budget <= 0:
		row["status"] = _("No Budget")
	elif flt(row["available"]) < 0:
		row["status"] = _("Over Budget")
	elif row["committed_percent"] > 90:
		row["status"] = _("Critical")
	elif row["committed_percent"] > 75:
		row["status"] = _("Warning")
	elif used:
		row["status"] = _("In Use")
	else:
		row["status"] = _("Unused")


def changes_of(budget):
	"""(supplement, reclass) of a budget: approved Additional Budget Requests on it; approved Budget Reclass
	Requests into it less out of it; within its dates."""
	window = {"cost_center": budget.cost_center, "account": budget.account, "start": budget.budget_start_date, "end": budget.budget_end_date}
	supplement = frappe.db.sql(
		"""select sum(amount) from `tabAdditional Budget Request` where docstatus = 1 and status = 'Approved'
		and cost_center = %(cost_center)s and account = %(account)s and posting_date between %(start)s and %(end)s""",
		window,
	)[0][0]
	moved = frappe.db.sql(
		"""select
			sum(case when to_cost_center = %(cost_center)s and to_account = %(account)s then amount else 0 end)
			- sum(case when from_cost_center = %(cost_center)s and from_account = %(account)s then amount else 0 end)
		from `tabBudget Reclass Request` where docstatus = 1 and status = 'Approved' and posting_date between %(start)s and %(end)s""",
		window,
	)[0][0]
	return flt(supplement), flt(moved)


def get_rows(filters):
	if not (filters.company and filters.fiscal_year):
		return []
	start, end = frappe.db.get_value("Fiscal Year", filters.fiscal_year, ["year_start_date", "year_end_date"])
	# the position on the To Date (today by default), the movements of From - To
	to_date = min(getdate(filters.to_date or nowdate()), getdate(end))
	from_date = max(getdate(filters.from_date or start), getdate(start))
	conditions, values = "", {"company": filters.company, "start": start, "end": end}
	if filters.cost_center:
		lft, rgt = frappe.db.get_value("Cost Center", filters.cost_center, ["lft", "rgt"])
		conditions += " and cc.lft >= %(lft)s and cc.rgt <= %(rgt)s"
		values.update(lft=lft, rgt=rgt)
	if filters.account:
		conditions += " and b.account = %(account)s"
		values["account"] = filters.account
	budgets = frappe.db.sql(
		f"""
		select b.name, b.cost_center, b.account, b.budget_amount, b.budget_start_date, b.budget_end_date, cc.lft, cc.rgt
		from `tabBudget` b join `tabCost Center` cc on cc.name = b.cost_center
		where b.company = %(company)s and b.docstatus = 1 and b.budget_against = 'Cost Center'
			and b.budget_start_date <= %(end)s and b.budget_end_date >= %(start)s {conditions}
		order by cc.lft, b.account
		""",
		values,
		as_dict=True,
	)
	rows, groups = [], {}
	for budget in budgets:
		amount = flt(budget.budget_amount)
		actual = budget_control.usage(budget, until=to_date).actual
		# reserved now: the documents' status (exact); on an earlier date: from their movements up to it
		reserved = budget_control.usage(budget).committed if to_date >= getdate(nowdate()) else budget_control.reserved_on(budget, to_date)
		moved = budget_control.movements(budget, from_date, to_date) if view_of(filters) == "Movements" else {}
		supplement, reclass = changes_of(budget)
		group = groups.get(budget.cost_center)
		if not group:
			group = {key: 0 for key in AMOUNTS}
			group.update(label=budget_control.short(budget.cost_center), title=budget.cost_center, row_name=budget.cost_center, indent=0, is_group=1)
			groups[budget.cost_center] = group
			rows.append(group)
		row = {
			# the account by its name (the number and full name on hover)
			"label": budget_control.short(budget.account).split(" - ", 1)[-1],
			"title": budget.account,
			"row_name": budget.name,
			"parent_row": budget.cost_center,
			"indent": 1,
			"budget_record": budget.name,
			"budget": amount,
			"allocated": amount - supplement - reclass,
			"supplement": supplement,
			"reclass": reclass,
			"to_date": budget_control.to_date_amount(budget, to_date),
			**{key: flt(moved.get(key)) for key in budget_control.MOVEMENTS},
			"actual": actual,
			"reserved": reserved,
			"available": amount - actual - reserved,
		}
		set_status(row)
		for key in AMOUNTS:
			group[key] += flt(row[key])
		rows.append(row)
	for group in groups.values():
		set_status(group)
	return rows


def summary(rows, filters):
	"""The totals (the table's cost centers summed: no total row, the cards say it)."""
	groups = [row for row in rows if row.get("is_group")]
	if not groups:
		return []
	total = {key: sum(flt(group[key]) for group in groups) for key in AMOUNTS}
	currency = frappe.get_cached_value("Company", filters.company, "default_currency")
	money = lambda value: fmt_money(value, precision=0, currency=currency)
	over = sum(1 for row in rows if row.get("budget_record") and row["available"] < 0)
	return [
		# the budget as it is now: Allocated + Supplement + Reclass
		{"label": _("Total Budget"), "value": money(total["allocated"] + total["supplement"] + total["reclass"]), "datatype": "Data"},
		{"label": _("Actual (GL)"), "value": money(total["actual"]), "datatype": "Data"},
		{"label": _("Reserved"), "value": money(total["reserved"]), "datatype": "Data"},
		{
			"label": _("Available · {0} over budget").format(over) if over else _("Available"),
			"value": money(total["available"]),
			"datatype": "Data",
			"indicator": "Red" if over or total["available"] < 0 else "Green",
		},
	]


def message():
	"""How to read it, as an info bar (Fluent's MessageBar): one line (the formula) and, opened, a glossary in
	three groups (position, v15's movements, status) whose status pills are the table's. Styled and opened /
	closed by the report's js (closed by default, remembered per browser)."""
	def terms(rows):
		return "".join(f"<dt>{term}</dt><dd>{text}</dd>" for term, text in rows)

	position = terms(
		[
			("Allocated", "Budget awal setahun."),
			("Supplement", "Tambahan dari Additional Budget Request yang approved."),
			("Reclass", "Masuk − keluar dari Budget Reclass Request yang approved."),
			("Actual (GL)", "Sudah dibukukan: Purchase Invoice, Journal Entry, Payment Voucher yang di-Post."),
			("Reserved", "Sudah diajukan, belum dibukukan: Expense Request belum jadi Purchase Invoice, Payment Voucher belum di-Post, Purchase Order belum ditagih."),
			("Available", "Yang masih bisa dipakai."),
		]
	)
	movements = terms(
		[
			("Reservation (+)", "Expense Request, Payment Voucher, Purchase Order dibuat."),
			("Consumption (−)", "Dibukukan lewat Purchase Invoice, atau Payment Voucher di-Post."),
			("Reversal (+)", "Purchase Invoice di-cancel: kembali ke Reserved."),
			("Release (−)", "Ditolak atau dibatalkan sebelum dibukukan; Purchase Order ditutup."),
		]
	)
	statuses = "".join(
		f'<li><span class="indicator-pill {color}">{label}</span><span>{text}</span></li>'
		for label, color, text in (
			("Unused", "gray", "Belum ada yang terpakai."),
			("In Use", "green", "Terpakai sampai 75%."),
			("Warning", "orange", "Di atas 75%."),
			("Critical", "red", "Di atas 90%."),
			("Over Budget", "red", "Available minus."),
		)
	)
	info = (
		'<svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true"><circle cx="10" cy="10" r="8.25" fill="none" '
		'stroke="currentColor" stroke-width="1.5"/><path d="M10 9v5" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/>'
		'<circle cx="10" cy="6.2" r="1" fill="currentColor"/></svg>'
	)
	return f"""
	<div class="imf-gb" role="note">
		<div class="imf-gb-head">
			<span class="imf-gb-icon">{info}</span>
			<b class="imf-gb-title">Cara membaca dashboard</b>
			<span class="imf-gb-formula">Available = Allocated + Supplement + Reclass − Actual − Reserved</span>
			<button type="button" class="btn btn-xs btn-default imf-gb-toggle">
				<span class="imf-gb-show">Lihat detail</span><span class="imf-gb-hide">Tutup</span>
			</button>
		</div>
		<div class="imf-gb-body">
			<div class="imf-gb-grid">
				<section class="imf-gb-card">
					<h4>Posisi budget</h4>
					<dl>{position}</dl>
				</section>
				<section class="imf-gb-card">
					<h4>Pergerakan <span class="imf-gb-tag">View: Movements</span></h4>
					<dl>{movements}</dl>
					<p class="imf-gb-note">Per periode From – To, dihitung dari tanggal di dokumen (bukan ledger terpisah).</p>
				</section>
				<section class="imf-gb-card">
					<h4>Status · Committed %</h4>
					<ul class="imf-gb-status">{statuses}</ul>
					<p class="imf-gb-note">Committed % = (Actual + Reserved) ÷ budget.</p>
				</section>
			</div>
			<p class="imf-gb-foot">Pilih tampilan di filter <b>View</b>: <b>Position</b> (posisi budget) · <b>Movements</b>
			(pergerakan periode From – To) · <b>Budget Changes</b> (Supplement, Reclass, Budget YTD). Posisi dihitung per
			<b>To Date</b>; kosongkan untuk hari ini. Klik ▸ di cost center untuk melihat akunnya.</p>
		</div>
	</div>"""
