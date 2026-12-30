# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""Estimated accruals (Accrual Management): an expense used but not billed yet, booked by estimate (expense against an accrued
liability) and settled when its bill comes or when it turns out not to be owed.

Each accrual is in the Accrual Register, made here with its Journal Entry or registered from one posted before
(plan-accrual-fase-1.md). What settles it is kept as Accrual Allocations, written by this module only; a register's balance and
status are read from its active ones. The ledger stays ERPNext's. An accrual is a journal's expense line, not the journal: one
entry may accrue several branches against one liability line.

Settled by a bill (plan-accrual-fase-2.md): a line of an Expense Request or Purchase Invoice ticked Accrual is matched to its
accrual by what it is (type, cost center, service reference, month), never by its amount (prepare). One match: Matched; none or
several: Review Required, not submitted until resolved, several by Accounting.
- Expense Request submitted: its accruals Reserved (reserve), so its budget counts only what is above them.
- Purchase Invoice submitted: the accruals reversed first (clear, before ERPNext books the expense and checks its budget), then
  recorded (finalize). All in the invoice's own database transaction: nothing here commits.
- Cancelled: the reversal after the invoice's own entries, else the budget would refuse it (restore).
- Payment Voucher (paid without an invoice): reserved when submitted, cleared when finance posts it, before its own journal. A
  line on the accrued account itself settles it directly, without a reversal.
- Adjustment: the estimate itself corrected, up or down, by an Accounts Manager (adjust).
- Accrual Release Request: what is no longer owed, taken back once approved, with no bill (release). It is neither cleared nor a variance.
Two at once: the registers are locked, and what is left of them is then read as last committed (for update), not as the
transaction first saw it."""

import frappe
from frappe import _
from frappe.utils import cint, flt, fmt_money, get_first_day, getdate

NEW, EXISTING = "New Journal Entry", "Existing Journal Entry"
# a document's lines that may settle an accrual, and what each bills without its taxes
VOUCHER = "Administrative Payment Voucher"
ACTUAL = {"Expense Request": "net_amount", "Purchase Invoice": "base_net_amount", VOUCHER: "amount"}
# who chooses among several accruals; who submits a bill far from its accrual (Accrual Type's Variance Reviewed Above)
REVIEWERS = ("Accounts User", "Accounts Manager")
VARIANCE_REVIEWERS = ("Accounts Manager",)
FIELDS = ("accrual_type", "service_reference", "service_period", "realization", "accrual_matching", "accrual_note", "accrual_register", "accrual_matched_by")
AMOUNTS = ("accrual_outstanding", "accrual_amount", "accrual_variance")


SWITCHES = ("enabled", "match_bills", "allow_release")


def settings(company):
	"""A company's Accrual Settings; everything off without them."""
	found = frappe.db.get_value("Accrual Settings", {"company": company}, [*SWITCHES, "variance_percent", "variance_amount"], as_dict=True)
	return found or frappe._dict(dict.fromkeys(SWITCHES, 0))


def is_enabled(company):
	return bool(settings(company).enabled)


def may_settle(doc):
	"""Its bills are matched: turned on for its company, or it has an accrual reserved already (what was begun is finished)."""
	of = settings(doc.company)
	if of.enabled and of.match_bills:
		return True
	begun = [doc.name, doc.get("expense_request")]
	return bool(frappe.db.exists("Accrual Allocation", {"reference_name": ["in", list(filter(None, begun)) or [""]], "status": "Reserved"}))


def matching_off(company):
	return _("Matching bills to accruals is not enabled for {0} (Accrual Settings): the lines are billed as any other, no accrual is settled.").format(company)


def check_release_allowed(company, accrual_type=None):
	check_enabled(company)
	if accrual_type and not frappe.get_cached_value("Accrual Type", accrual_type, "allow_release"):
		frappe.throw(_("Accruals of {0} are not released (Accrual Type: Can Be Released).").format(frappe.bold(accrual_type)), title=_("Not Allowed"))
	if not settings(company).allow_release:
		frappe.throw(_("Releasing accruals is turned off for {0} (Accrual Settings).").format(frappe.bold(company)), title=_("Not Allowed"))


def check_enabled(company):
	if not is_enabled(company):
		frappe.throw(
			_("Accrual Management is not enabled for {0} (Accrual Settings).").format(frappe.bold(company)), title=_("Not Enabled")
		)


# ---- the journal's lines


def journal_line(journal_entry, row, accrued_account, register=None):
	"""The journal's expense line {posting_date, account, cost_center, project, amount, remark}, checked: posted, not
	reversed, against this accrued account, and not registered already (but by this register)."""
	journal = frappe.db.get_value(
		"Journal Entry", journal_entry, ["name", "docstatus", "company", "posting_date", "reversal_of", "user_remark", "accrual_register"], as_dict=True
	)
	line = frappe.db.get_value(
		"Journal Entry Account",
		{"name": row, "parent": journal_entry},
		["account", "cost_center", "project", "debit", "credit", "user_remark"],
		as_dict=True,
	)
	if not journal or not line:
		frappe.throw(_("Choose the line of the Journal Entry this accrual was booked on."), title=_("No Journal Line"))
	if journal.docstatus != 1:
		frappe.throw(_("Journal Entry {0} is not submitted.").format(frappe.bold(journal.name)))
	reversed_by = frappe.db.get_value("Journal Entry", {"reversal_of": journal.name, "docstatus": 1})
	if journal.reversal_of or reversed_by:
		frappe.throw(
			_("Journal Entry {0} is reversed ({1}): nothing of it is outstanding.").format(
				frappe.bold(journal.name), reversed_by or journal.reversal_of
			),
			title=_("Reversed Already"),
		)
	if journal.accrual_register:
		frappe.throw(_("Journal Entry {0} is accrual {1}'s own.").format(frappe.bold(journal.name), frappe.bold(journal.accrual_register)), title=_("Registered Already"))
	if flt(line.debit) <= 0 or frappe.get_cached_value("Account", line.account, "root_type") != "Expense":
		frappe.throw(_("The line of {0} is not an expense's debit.").format(frappe.bold(journal.name)))
	taken = frappe.db.get_value(
		"Accrual Register", {"journal_entry_row": row, "docstatus": ["<", 2], "name": ["!=", register or ""]}
	)
	if taken:
		frappe.throw(_("This line is registered already: {0}.").format(frappe.bold(taken)), title=_("Registered Already"))
	line.update(posting_date=journal.posting_date, company=journal.company, remark=line.user_remark or journal.user_remark)
	line.free = _free_credit(journal.name, accrued_account, register)
	if line.free <= 0:
		frappe.throw(
			_("Journal Entry {0} has no credit left on {1} to register.").format(frappe.bold(journal.name), frappe.bold(accrued_account)),
			title=_("Another Account"),
		)
	line.amount = min(flt(line.debit), line.free)
	return line


def _free_credit(journal_entry, accrued_account, register=None):
	"""What the journal credited to the accrued account, less what is registered of it (submitted registers)."""
	credit = frappe.db.sql(
		"select sum(credit) - sum(debit) from `tabJournal Entry Account` where parent = %s and account = %s",
		(journal_entry, accrued_account),
	)[0][0]
	registered = frappe.db.sql(
		"""select sum(amount) from `tabAccrual Register` where journal_entry = %s and accrued_account = %s and docstatus = 1
			and name != %s""",
		(journal_entry, accrued_account, register or ""),
	)[0][0]
	return flt(flt(credit) - flt(registered), 2)


@frappe.whitelist()
def unregistered_lines(accrual_type: str, from_date: str | None = None, to_date: str | None = None):
	"""The posted journal lines that can be registered as this type's accruals (its expense against its accrued account),
	newest first: for the register's Choose Journal Line."""
	frappe.has_permission("Accrual Register", "create", throw=True)
	frappe.has_permission("Journal Entry", "read", throw=True)
	kind = frappe.get_doc("Accrual Type", accrual_type)
	kind.check_permission("read")
	rows = frappe.db.sql(
		"""select line.name as row_name, je.name as journal_entry, je.posting_date, line.cost_center, line.debit,
			coalesce(nullif(line.user_remark, ''), je.user_remark) as remark
		from `tabJournal Entry Account` line join `tabJournal Entry` je on je.name = line.parent
		where je.docstatus = 1 and je.company = %(company)s and line.account = %(expense)s and line.debit > 0
			and ifnull(je.reversal_of, '') = '' and ifnull(je.accrual_register, '') = ''
			and not exists (select name from `tabJournal Entry` back where back.reversal_of = je.name and back.docstatus = 1)
			and exists (select name from `tabJournal Entry Account` other where other.parent = je.name
				and other.account = %(accrued)s and other.credit > 0)
			and not exists (select name from `tabAccrual Register` reg where reg.journal_entry_row = line.name and reg.docstatus < 2)
			and (%(from_date)s is null or je.posting_date >= %(from_date)s) and (%(to_date)s is null or je.posting_date <= %(to_date)s)
		order by je.posting_date desc, je.name desc, line.idx limit 200""",
		{
			"company": kind.company,
			"expense": kind.expense_account,
			"accrued": kind.accrued_account,
			"from_date": from_date or None,
			"to_date": to_date or None,
		},
		as_dict=True,
	)
	# (only the journals this user may read)
	readable = set(frappe.get_list("Journal Entry", {"name": ["in", [r.journal_entry for r in rows] or [""]]}, pluck="name", limit_page_length=0))
	return [row for row in rows if row.journal_entry in readable]


# ---- the register's journal


def make_journal(register):
	"""The accrual booked: its expense against its accrued liability, both on its cost center; submitted. Within budget as any
	journal (ERPNext checks it)."""
	journal = frappe.new_doc("Journal Entry")
	journal.update(
		{
			"voucher_type": "Journal Entry",
			"company": register.company,
			"posting_date": register.posting_date,
			"accrual_register": register.name,
			"user_remark": register.describe(),
		}
	)
	# (the site's own branch field on the journal, by which it is numbered)
	for field in ("custom_otobitz_branch", "branch"):
		if register.branch and journal.meta.has_field(field):
			journal.set(field, register.branch)
	shared = {"cost_center": register.cost_center, "project": register.project, "user_remark": register.describe()}
	journal.append("accounts", {"account": register.expense_account, "debit_in_account_currency": register.amount, **shared})
	journal.append("accounts", {"account": register.accrued_account, "credit_in_account_currency": register.amount, **shared})
	journal.insert()
	journal.submit()
	return journal


# ---- its balance


def settled(register):
	"""{cleared, released, adjusted} of a register: its active allocations, as last committed (its register locked by the
	caller). An adjustment is not settled: it is added to the estimate (below zero: taken off it)."""
	total = frappe._dict(cleared=0.0, released=0.0, adjusted=0.0)
	for kind, amount in frappe.db.sql(
		"select allocation_type, allocated_amount from `tabAccrual Allocation` where accrual_register = %s and status = 'Active' for update",
		register,
	):
		total[{"Release": "released", "Adjustment": "adjusted"}.get(kind, "cleared")] += flt(amount)
	return total


def status_of(docstatus, amount, cleared, released):
	if docstatus != 1:
		return "Cancelled" if docstatus == 2 else "Draft"
	if not flt(cleared, 2) and not flt(released, 2):
		return "Open"
	if flt(amount - cleared - released, 2) > 0:
		return "Partially Settled"
	return "Cleared" if not flt(released, 2) else "Released" if not flt(cleared, 2) else "Closed"


def refresh_balance(register):
	"""A register's cleared, released, outstanding and status, from its active allocations: after each change of them."""
	doc = frappe.db.get_value("Accrual Register", register, ["docstatus", "amount"], as_dict=True, for_update=True)
	total = settled(register)
	estimate = flt(doc.amount + total.adjusted, 2)
	outstanding = flt(estimate - total.cleared - total.released, 2) if doc.docstatus == 1 else 0
	if outstanding < 0:
		frappe.throw(_("More would be settled of {0} than its accrual.").format(frappe.bold(register)), title=_("Over-clearing"))
	values = {
		"adjustment_amount": total.adjusted,
		"cleared_amount": total.cleared,
		"released_amount": total.released,
		"outstanding_accrual": outstanding,
		"status": status_of(doc.docstatus, estimate, total.cleared, total.released),
	}
	frappe.db.set_value("Accrual Register", register, values)
	return values


def month(date):
	return get_first_day(date) if date else None


# ---- matching: a document's lines to their accruals


def lines(doc):
	return [row for row in doc.get("items") or [] if cint(row.get("is_accrual"))]


def settling(doc):
	"""Its lines that settle something (one billed after its accrual's release only refers to it)."""
	return [row for row in lines(doc) if row.accrual_matching == "Matched"]


def account_of(row):
	return row.get("expense_account") or row.get("account")


def settles_nothing(doc):
	"""A return, or money received."""
	return bool(doc.get("is_return")) or doc.get("direction") == "Receive"


def prepare(doc, method=None):
	"""validate of an Expense Request / Purchase Invoice / Payment Voucher: each accrual line's match, allocation and
	variance, set here whatever the form sent."""
	if doc.docstatus == 2:
		return
	if doc.doctype != "Expense Request" and doc.docstatus == 0:
		# (an amended one: the cancelled document's)
		doc.accrual_journal = None
	off = settles_nothing(doc) or (lines(doc) and not may_settle(doc))
	if off and not settles_nothing(doc):
		frappe.msgprint(matching_off(doc.company), indicator="orange", title=_("Not Enabled"))
	before = {row.name: row for row in (doc.get_doc_before_save() or {}).get("items") or []} if not doc.is_new() else {}
	match_lines(doc, before, off=off)


def match_lines(doc, before=None, off=False, lock=False):
	taken = {}
	for row in doc.get("items") or []:
		if off:
			row.is_accrual = 0
		if not cint(row.get("is_accrual")):
			for field in FIELDS:
				row.set(field, None)
			for field in AMOUNTS:
				row.set(field, 0)
			continue
		match_line(doc, row, (before or {}).get(row.name), taken, lock)


def match_line(doc, row, before, taken, lock=False):
	"""One line: its accrual_register, status and note, and what of the accrual it settles. `taken`: what this document's
	lines above settle, by register."""
	actual = flt(row.get(ACTUAL[doc.doctype]))
	row.service_reference = (row.service_reference or "").strip()
	row.service_period = month(row.service_period)
	row.accrual_note = None
	register, note = find(doc, row, before, taken, lock)
	if not register:
		if row.accrual_matched_by != "Manual":
			row.accrual_register = None
		row.update({"accrual_matching": "Review Required", "accrual_note": (note or "")[:240], "accrual_outstanding": 0, "accrual_amount": 0, "accrual_variance": 0})
		return
	row.accrual_register = register.name
	if register.get("is_released"):
		# (nothing left to reverse: a plain expense, that says which accrual it was)
		row.update({"accrual_matching": "Released", "accrual_matched_by": "Automatic", "realization": None, "accrual_outstanding": 0, "accrual_amount": 0, "accrual_variance": 0})
		row.accrual_note = _("{0} was released: booked as a plain expense, nothing is reversed again.").format(register.name)
		return
	row.accrual_outstanding = register.available
	kind = frappe.get_cached_doc("Accrual Type", row.accrual_type)
	row.realization = row.realization or kind.default_realization or None
	if is_direct(row, register):
		# (the line's own debit of the liability: as much as it is, no more)
		row.accrual_amount = actual if actual <= register.available else 0
		row.realization = "Final" if actual == register.available else "Partial"
		if not row.accrual_amount:
			note = _("It pays more than the accrual has outstanding: put the rest on a line of its expense account.")
	elif row.realization == "Final":
		row.accrual_amount = register.available
	elif row.realization == "Partial":
		row.accrual_amount = flt(row.accrual_amount) if 0 < flt(row.accrual_amount) <= register.available else min(actual, register.available)
	else:
		row.accrual_amount = 0
		note = _("Choose Final (settles all that is outstanding) or Partial.")
	row.accrual_variance = flt(actual - flt(row.accrual_amount), 2) if row.accrual_amount else 0
	row.accrual_matching = "Review Required" if note else "Matched"
	above = above_limit(row, doc.company, kind)
	row.accrual_note = note or (above and _("Variance above {0}: waits for an Accounts Manager to submit the invoice (a voucher: to post it).").format(above)) or None
	taken[register.name] = taken.get(register.name, 0) + flt(row.accrual_amount)


def find(doc, row, before, taken, lock):
	"""(the line's accrual with what is `available` of it, or None; why not)."""
	kind = row.accrual_type and frappe.get_cached_doc("Accrual Type", row.accrual_type)
	if not kind or (kind.service_period_required and not row.service_period):
		return None, _("Choose the accrual it settles, or give its Accrual Type and Service Period.")
	if kind.company != doc.company or not kind.enabled:
		return None, _("{0} is not an accrual type of {1}, or is disabled.").format(kind.type_name, doc.company)
	if kind.service_reference_required and not row.service_reference:
		return None, _("Give the Service Reference (customer or meter number).")
	if cint(row.get("is_deferred")) or cint(row.get("enable_deferred_expense")):
		return None, _("A deferred line cannot settle an accrual: untick one of them.")
	found = candidates(doc, row, taken, lock)
	if not found:
		gone = settled_already(doc, row)
		if gone and flt(gone.released_amount) and account_of(row) != gone.accrued_account:
			return frappe._dict(gone, is_released=True), None
		if gone:
			return None, _("Accrual {0} has nothing left to settle. Untick Accrual if this is another bill.").format(gone.name)
		return None, _("No open accrual of this service and month. Untick Accrual if it was never accrued.")
	chosen = next((c for c in found if c.name == row.accrual_register), None)
	if len(found) == 1:
		row.accrual_matched_by = "Automatic"
		chosen = found[0]
	elif chosen and (is_kept(row, before) or set(REVIEWERS) & set(frappe.get_roles())):
		row.accrual_matched_by = "Manual"
	else:
		row.accrual_matched_by = None
		return None, _("Several accruals match: {0}. Accounting chooses the Accrual Reference.").format(", ".join(c.name for c in found))
	if account_of(row) != chosen.expense_account and not is_direct(row, chosen):
		return None, _("{0} was accrued on {1}: use the same Expense Account.").format(chosen.name, chosen.expense_account)
	return chosen, None


def is_direct(row, register):
	"""The line debits the accrued liability itself: nothing to reverse."""
	return account_of(row) == register.accrued_account


def settled_already(doc, row):
	"""The accrual of this service and month nothing is outstanding of: cleared, or released."""
	return frappe.db.get_value(
		"Accrual Register",
		{"docstatus": 1, "company": doc.company, "accrual_type": row.accrual_type, "cost_center": row.cost_center, "service_period": row.service_period or ["is", "not set"],
			"status": ["in", ["Released", "Closed", "Cleared"]], **({"service_reference": row.service_reference} if row.service_reference else {})},
		["name", "released_amount", "accrued_account"], as_dict=True,
	)  # fmt: skip


def is_kept(row, before):
	"""The accrual Accounting chose, saved again by someone else with nothing of its identity changed."""
	return bool(
		before
		and before.get("accrual_matched_by") == "Manual"
		and before.get("accrual_matching") == "Matched"
		and all((before.get(f) or "") == (row.get(f) or "") for f in ("accrual_type", "service_reference", "cost_center", "accrual_register"))
		and month(before.get("service_period")) == month(row.service_period)
	)


def candidates(doc, row, taken, lock=False):
	"""The open accruals this line may settle, oldest first, each with what is available of it: outstanding, less what others
	reserved and this document's other lines take."""
	return still_open(
		doc, row, taken,
		# (a type may do without the month: then any month's, and one recorded without it is of every month)
		"""accrual_type = %(type)s and (%(period)s is null or service_period = %(period)s or service_period is null) and (%(reference)s = '' or service_reference = %(reference)s)""",
		{"type": row.accrual_type, "period": row.service_period, "reference": row.service_reference}, lock,
	)  # fmt: skip


def still_open(doc, row, taken, condition, values, lock=False):
	"""The accruals of the line's cost center under `condition`, as candidates."""
	own = own_reservation(doc, row)
	# (a type told apart by its supplier: another supplier's bill does not settle it)
	found = []
	for reg in frappe.db.sql(
		f"""select name, outstanding_accrual, expense_account, accrued_account, journal_entry, supplier, accrual_type, service_name,
			service_reference, service_period
		from `tabAccrual Register` where docstatus = 1 and company = %(company)s and cost_center = %(center)s and {condition} and outstanding_accrual > 0
		order by posting_date, name {"for update" if lock else ""}""",
		{"company": doc.company, "center": row.cost_center, **values},
		as_dict=True,
	):
		other = doc.get("supplier") and reg.supplier and reg.supplier != doc.supplier
		if other and frappe.get_cached_value("Accrual Type", reg.accrual_type, "supplier_required"):
			continue
		reserved = frappe.db.sql(
			f"""select name, allocated_amount from `tabAccrual Allocation` where accrual_register = %s and status = 'Reserved'
			{"for update" if lock else ""}""",
			reg.name,
		)
		others = sum(flt(amount) for name, amount in reserved if name != own)
		reg.available = flt(flt(reg.outstanding_accrual) - others - flt(taken.get(reg.name)), 2)
		# (its journal reversed by hand: nothing of it is owed any more)
		if reg.available > 0 and not frappe.db.exists("Journal Entry", {"reversal_of": reg.journal_entry, "docstatus": 1}):
			found.append(reg)
	return found


def own_reservation(doc, row):
	"""The reservation the line already has: a request's or voucher's own, or that of the request line an invoice bills."""
	doctype, reference = (doc.doctype, row.name) if doc.doctype != "Purchase Invoice" else ("Expense Request", row.get("expense_request_item"))
	return reference and frappe.db.get_value(
		"Accrual Allocation", {"reference_doctype": doctype, "reference_row": reference, "status": "Reserved"}
	)


def above_limit(row, company, kind=None):
	"""The limit its variance is above, as text ("10%", "Rp 500.000"), or None: the percent of its type, else the company's; the
	amount likewise."""
	if not row.accrual_amount:
		return None
	kind = kind or frappe.get_cached_doc("Accrual Type", row.accrual_type)
	of = settings(company)
	percent, amount = flt(kind.variance_threshold) or flt(of.variance_percent), flt(kind.variance_amount) or flt(of.variance_amount)
	variance = abs(flt(row.accrual_variance))
	if percent and variance > flt(row.accrual_amount) * percent / 100:
		return f"{percent:g}%"
	return fmt_money(amount, currency=company_currency(company)) if amount and variance > amount else None


def match_locked(doc):
	"""The lines matched again with their registers locked (in one order for everyone, so two documents wait, not deadlock)."""
	for name in sorted({row.accrual_register for row in lines(doc) if row.accrual_register}):
		frappe.db.get_value("Accrual Register", name, "name", for_update=True)
	before = {} if doc.is_new() else {row.name: row for row in frappe.get_doc(doc.doctype, doc.name).items}
	match_lines(doc, before, lock=True)


def check_matched(doc):
	"""On submit: every accrual line matched, or it is held."""
	notes = [_("Row {0}: {1}").format(row.idx, row.accrual_note or _("not matched")) for row in lines(doc) if row.accrual_matching not in ("Matched", "Released")]
	if notes:
		frappe.throw("<br>".join(notes), title=_("Accrual Review Required"))


def choices(doc, row):
	"""The open accruals on the line's own account and cost center: what its bill may settle."""
	if not account_of(row) or not row.get("cost_center"):
		return []
	return still_open(doc, row, {}, "expense_account = %(account)s", {"account": account_of(row)})


def look_up(doc):
	"""The form's lines not looked at yet, by their account and cost center (plan-accrual-tabel.md): one accrual open, the line
	settles it; several, what they share is filled in and the user chooses; none, a plain expense. {row name: its choices}."""
	found = {}
	taken = {row.accrual_register for row in lines(doc) if row.accrual_register and row.realization != "Partial"}
	for row in doc.get("items") or []:
		found[row.name] = choices(doc, row)
		if cint(row.get("is_accrual")) or cint(row.get("accrual_skipped")) or cint(row.get("is_deferred")) or cint(row.get("enable_deferred_expense")):
			continue
		free = [reg for reg in found[row.name] if reg.name not in taken]
		if not free:
			continue
		row.is_accrual = 1
		for field in ("accrual_type", "service_reference", "service_period"):
			shared = {reg[field] for reg in free}
			row.set(field, shared.pop() if len(shared) == 1 else None)
		if len(free) == 1:
			row.accrual_register = free[0].name
			taken.add(free[0].name)
	return found


def hints(doc, found):
	"""{row name: why nothing is settled} for a line on an accrual type's account without an open accrual."""
	accounts = frappe._dict(frappe.get_all("Accrual Type", {"company": doc.company, "enabled": 1}, ["expense_account", "type_name"], as_list=True))
	return {
		row.name: _("belum ada accrual {0} yang terbuka untuk {1}, jadi dicatat sebagai biaya biasa").format(accounts[account_of(row)], frappe.get_cached_value("Cost Center", row.cost_center, "cost_center_name"))
		for row in doc.get("items") or []
		if account_of(row) in accounts and row.get("cost_center") and not found.get(row.name) and not cint(row.get("is_accrual"))
	}


@frappe.whitelist(methods=["POST"])
def suggest(doc: str | dict, find_new: bool | int = False):
	"""The accrual lines of the document as it is on the screen, matched: {row name: its fields, its choices and hint}, for the
	form. find_new: the lines not looked at yet too (look_up)."""
	doc = frappe.get_doc(frappe.parse_json(doc))
	if doc.doctype not in ACTUAL:
		frappe.throw(_("No accrual matching for {0}.").format(doc.doctype))
	doc.check_permission("read") if not doc.is_new() else frappe.has_permission(doc.doctype, "create", throw=True)
	before = {} if doc.is_new() else {row.name: row for row in frappe.get_doc(doc.doctype, doc.name).items}
	off = settles_nothing(doc) or not may_settle(doc)
	if off and lines(doc) and not settles_nothing(doc):
		frappe.msgprint(matching_off(doc.company), indicator="orange", alert=True)
	found = look_up(doc) if not off and cint(find_new) else {row.name: choices(doc, row) for row in doc.items if not off}
	match_lines(doc, before, off=off)
	hint = hints(doc, found) if not off else {}
	shown = ("name", "service_name", "accrual_type", "service_reference", "service_period", "available")
	return {
		row.name: {
			**{f: row.get(f) for f in ("is_accrual", *FIELDS, *AMOUNTS)},
			"choices": [{f: reg.get(f) for f in shown} for reg in found.get(row.name) or []],
			"hint": hint.get(row.name),
		}
		for row in doc.items
	}


# ---- the Expense Request, the Payment Voucher: reserved


def reserve(request):
	"""before_submit, ahead of its budget check: its accruals reserved, so no other document takes them."""
	if not lines(request):
		return
	match_locked(request)
	check_matched(request)
	for row in settling(request):
		allocation(request, row, "Reserved").insert(ignore_permissions=True)


def drop_reservation(request):
	"""Rejected or cancelled: its accruals free again."""
	for name in frappe.get_all(
		"Accrual Allocation", {"reference_doctype": request.doctype, "reference_name": request.name, "status": "Reserved"}, pluck="name"
	):
		frappe.get_doc("Accrual Allocation", name).update({"status": "Cancelled"}).save(ignore_permissions=True)


def allocation(doc, row, status, **values):
	return frappe.get_doc(
		{
			"doctype": "Accrual Allocation",
			"accrual_register": row.accrual_register,
			"company": doc.company,
			"allocation_type": values.pop("allocation_type", "Clearing"),
			"status": status,
			"posting_date": doc.get("posting_date") if status == "Active" else None,
			"reference_doctype": doc.doctype,
			"reference_name": doc.name,
			"reference_row": row.name,
			"allocated_amount": row.accrual_amount,
			"actual_amount": row.get(ACTUAL[doc.doctype]),
			"variance": row.accrual_variance,
			"realization": row.realization,
			"matching_method": row.accrual_matched_by,
			**values,
		}
	)


# ---- the Purchase Invoice, the Payment Voucher: cleared


def clear(invoice, method=None):
	"""before_submit of an invoice, or just before a voucher's journal: its lines matched again with their registers locked, and
	their accruals reversed on its date. The expense is booked after, its budget checked with the accrual out of it."""
	invoice.flags.accrual_cleared = None
	if settles_nothing(invoice):
		return
	check_request_lines(invoice)
	rows = lines(invoice)
	if not rows:
		return
	if not may_settle(invoice):
		if settling(invoice):
			frappe.throw(matching_off(invoice.company), title=_("Not Enabled"))
		return
	match_locked(invoice)
	check_matched(invoice)
	rows = settling(invoice)
	if not rows:
		return
	far = [row for row in rows if above_limit(row, invoice.company)]
	if far and not set(VARIANCE_REVIEWERS) & set(frappe.get_roles()):
		frappe.throw(
			_("Row {0}: the bill is {1} from its accrual, above the limit of {2}. An Accounts Manager submits this invoice (a voucher: posts it).").format(
				far[0].idx, frappe.bold(fmt_money(abs(far[0].accrual_variance), currency=company_currency(invoice.company))), above_limit(far[0], invoice.company)
			),
			title=_("Variance Review Required"),
		)
	parts = []
	for row in rows:
		register = frappe.get_doc("Accrual Register", row.accrual_register)
		if getdate(invoice.posting_date) < getdate(register.posting_date):
			frappe.throw(
				_("Row {0}: accrual {1} is of {2}: the invoice cannot be posted before it.").format(
					row.idx, frappe.bold(register.name), frappe.format_value(register.posting_date, {"fieldtype": "Date"})
				),
				title=_("Before Its Accrual"),
			)
		if not is_direct(row, register):
			parts.append((register, row.accrual_amount))
	journal = make_reversal(invoice, parts, _("Accrual settled by {0}")).name if parts else None
	invoice.flags.accrual_cleared = frappe._dict(journal=journal)


def check_request_lines(invoice):
	"""An invoice of an Expense Request that settles accruals settles them too: else the expense is booked twice."""
	if not invoice.get("expense_request"):
		return
	billed = {row.get("expense_request_item") for row in lines(invoice) if row.accrual_matching != "Released"}
	for held in frappe.get_all(
		"Accrual Allocation",
		{"reference_doctype": "Expense Request", "reference_name": invoice.expense_request, "status": "Reserved"},
		["reference_row", "accrual_register"],
	):
		if held.reference_row not in billed:
			frappe.throw(
				_("Expense Request {0} settles accrual {1}, but no line of this invoice does: tick Accrual on its line, or cancel the request.").format(
					frappe.bold(invoice.expense_request), frappe.bold(held.accrual_register)
				),
				title=_("Accrual Left Out"),
			)


def make_reversal(doc, parts, remark, add=False):
	"""Accruals taken back, `parts`: [(register, amount)]: each one's accrued liability against its expense, on the accounts and
	dimensions it was booked on, for what is settled (not for what is billed). One journal per document, submitted; its user may
	have no right to journals: the document is what was authorised. add: the other way round, more accrued (adjust)."""
	journal = frappe.new_doc("Journal Entry")
	journal.update(
		{
			"voucher_type": "Journal Entry",
			"company": doc.company,
			"posting_date": doc.posting_date,
			"accrual_register": parts[0][0].name if len({register.name for register, amount in parts}) == 1 else None,
			"user_remark": remark.format(doc.name),
		}
	)
	journal.flags.ignore_permissions = True
	for register, amount in parts:
		for field in ("custom_otobitz_branch", "branch"):
			if register.branch and journal.meta.has_field(field) and not journal.get(field):
				journal.set(field, register.branch)
		expense, liability = recognised_lines(register)
		of = {"user_remark": f"{register.describe()} ({doc.name})"}
		sides = [({"account": register.accrued_account, **liability}, "debit"), ({"account": register.expense_account, **expense}, "credit")]
		if add:
			sides = [(sides[1][0], "debit"), (sides[0][0], "credit")]
		for line, side in sides:
			journal.append("accounts", {**line, f"{side}_in_account_currency": amount, **of})
	from erpnext.accounts.doctype.budget.budget import BudgetError

	try:
		journal.insert()
		journal.submit()
	except BudgetError as error:
		if add:
			raise
		# (ERPNext refuses any journal on an account still over its budget, one that lowers it too)
		frappe.throw(
			str(error) + "<br>" + _("The accrual's reversal is refused: the account stays over budget even after it. Ask for an Additional Budget, or submit as the company's budget exception role."),
			BudgetError,
			title=_("Budget Exceeded"),
		)
	return journal


def recognised_lines(register):
	"""The dimensions (cost center, project, the site's own) of the journal lines that recognised it: its expense, and the
	liability line of its cost center (else the journal's first on that account)."""
	from erpnext.accounts.doctype.accounting_dimension.accounting_dimension import get_accounting_dimensions

	fields = ["cost_center", "project", *get_accounting_dimensions()]
	rows = frappe.get_all(
		"Journal Entry Account", {"parent": register.journal_entry}, ["name", "account", "credit", *fields], order_by="idx"
	)
	expense = next(row for row in rows if row.name == register.journal_entry_row)
	credits = [row for row in rows if row.account == register.accrued_account and flt(row.credit) > 0]
	liability = next((row for row in credits if row.cost_center == register.cost_center), credits[0])
	return tuple({field: row.get(field) for field in fields} for row in (expense, liability))


def finalize(invoice, method=None, booked_by=None):
	"""on_submit (a voucher: posted), its own entries booked: what it settled recorded, the reservation used. `booked_by`: the
	voucher's journal, which itself settles its direct lines (an invoice's are its own entries)."""
	cleared = invoice.flags.accrual_cleared
	if not cleared:
		return
	for row in settling(invoice):
		reservation = own_reservation(invoice, row)
		if reservation:
			use_reservation(reservation)
		direct = account_of(row) == frappe.db.get_value("Accrual Register", row.accrual_register, "accrued_account")
		allocation(
			invoice, row, "Active", reservation=reservation, allocation_type="Direct Clearing" if direct else "Clearing",
			journal_entry=booked_by if direct else cleared.journal,
		).insert(ignore_permissions=True)  # fmt: skip
		if invoice.doctype == VOUCHER:
			# (matched again when posted: the line says what was settled)
			row.db_update()
	for register in sorted({row.accrual_register for row in settling(invoice)}):
		refresh_balance(register)
	invoice.flags.accrual_cleared = None
	invoice.db_set("accrual_journal", cleared.journal, update_modified=False)


def use_reservation(name):
	frappe.get_doc("Accrual Allocation", name).update({"status": "Used"}).save(ignore_permissions=True)


def restore(invoice, method=None):
	"""on_cancel, the document's own entries taken back: its reversal (or release) too, the accruals outstanding again, reserved
	as before for the Expense Request (approved again, see update_from_invoice) or voucher that is still submitted."""
	settled_by = frappe.get_all(
		"Accrual Allocation",
		{"reference_doctype": invoice.doctype, "reference_name": invoice.name, "status": "Active"},
		["name", "accrual_register", "journal_entry", "reservation"],
	)
	for name in sorted({row.journal_entry for row in settled_by if row.journal_entry}):
		journal = frappe.get_doc("Journal Entry", name)
		if journal.docstatus == 1:
			journal.flags.ignore_links = True
			journal.flags.ignore_permissions = True
			journal.cancel()
	if invoice.doctype == VOUCHER and invoice.get("accrual_journal"):
		invoice.db_set("accrual_journal", None, update_modified=False)
	for row in settled_by:
		frappe.get_doc("Accrual Allocation", row.name).update({"status": "Cancelled"}).save(ignore_permissions=True)
		if row.reservation:
			held = frappe.get_doc("Accrual Allocation", row.reservation)
			request = frappe.db.get_value(held.reference_doctype, held.reference_name, ["docstatus", "status"], as_dict=True)
			if held.status == "Used":
				# (a voucher or release cancelled itself: nothing is held for it any more)
				live = request and request.docstatus == 1 and request.status != "Rejected"
				held.update({"status": "Reserved" if live else "Cancelled"}).save(ignore_permissions=True)
	for register in sorted({row.accrual_register for row in settled_by}):
		refresh_balance(register)


# ---- the Accrual Release Request: taken back without a bill


def available_of(register, lock=False):
	"""What of a register nobody settles or has reserved."""
	found = frappe.db.get_value("Accrual Register", {"name": register, "docstatus": 1}, ["outstanding_accrual", "journal_entry"], as_dict=True, for_update=lock)
	# (its journal reversed by hand: nothing of it is owed any more, as candidates)
	if not found or frappe.db.exists("Journal Entry", {"reversal_of": found.journal_entry, "docstatus": 1}):
		return 0
	return flt(flt(found.outstanding_accrual) - reserved_of(register, lock), 2)


def reserved_of(register, lock=False):
	"""What of it documents not finished yet hold."""
	return flt(
		frappe.db.sql(
			f"""select sum(allocated_amount) from `tabAccrual Allocation` where accrual_register = %s and status = 'Reserved'
			{"for update" if lock else ""}""",
			register,
		)[0][0]
	)


def check_releasable(doc, lock=False):
	available = available_of(doc.accrual_register, lock)
	if flt(doc.release_amount) > available:
		frappe.throw(
			_("Only {0} of {1} can be released: the rest is settled, or reserved by a document waiting for its approval or invoice.").format(
				frappe.bold(fmt_money(max(available, 0), currency=company_currency(doc.company))), frappe.bold(doc.accrual_register)
			),
			title=_("Above What Is Outstanding"),
		)


def reserve_release(doc):
	"""before_submit: its amount reserved while it waits for its approval."""
	check_releasable(doc, lock=True)
	release_allocation(doc, "Reserved").insert(ignore_permissions=True)


def release_allocation(doc, status, **values):
	return frappe.get_doc(
		{
			"doctype": "Accrual Allocation",
			"accrual_register": doc.accrual_register,
			"company": doc.company,
			"allocation_type": "Release",
			"status": status,
			"posting_date": doc.posting_date if status == "Active" else None,
			"reference_doctype": doc.doctype,
			"reference_name": doc.name,
			"allocated_amount": doc.release_amount,
			**values,
		}
	)


def release(doc):
	"""Approved: its journal posted and recorded, its reservation used."""
	check_release_allowed(doc.company, doc.accrual_type)
	frappe.db.get_value("Accrual Register", doc.accrual_register, "name", for_update=True)
	reservation = frappe.db.get_value(
		"Accrual Allocation", {"reference_doctype": doc.doctype, "reference_name": doc.name, "status": "Reserved"}
	)
	if not reservation:
		frappe.throw(_("{0} has nothing reserved to release.").format(frappe.bold(doc.name)))
	journal = make_reversal(doc, [(frappe.get_doc("Accrual Register", doc.accrual_register), doc.release_amount)], _("Accrual released by {0}"))
	use_reservation(reservation)
	release_allocation(doc, "Active", journal_entry=journal.name, reservation=reservation).insert(ignore_permissions=True)
	refresh_balance(doc.accrual_register)
	doc.db_set("journal_entry", journal.name)


# ---- the estimate corrected


@frappe.whitelist(methods=["POST"])
def adjust(register: str, direction: str, amount: float, posting_date: str, reason: str):
	"""An open accrual's estimate raised or lowered by `amount`, booked on its own accounts (plan-accrual-adjustment.md)."""
	frappe.only_for("Accounts Manager")
	doc = frappe.get_doc("Accrual Register", register, for_update=True)
	doc.check_permission("write")
	check_enabled(doc.company)
	amount, up = flt(amount, 2), direction == "Increase"
	if direction not in ("Increase", "Decrease") or amount <= 0:
		frappe.throw(_("Give how much the estimate is raised or lowered by, above zero."))
	if not (reason or "").strip():
		frappe.throw(_("Give the reason of the adjustment."), frappe.MandatoryError)
	reversed_by = frappe.db.exists("Journal Entry", {"reversal_of": doc.journal_entry, "docstatus": 1})
	if doc.docstatus != 1 or flt(doc.outstanding_accrual) <= 0 or reversed_by:
		frappe.throw(_("Nothing is outstanding of {0}: there is no estimate to adjust.").format(frappe.bold(doc.name)), title=_("Not Open"))
	if getdate(posting_date) < getdate(doc.posting_date):
		frappe.throw(_("An adjustment is not posted before its accrual."), title=_("Before Its Accrual"))
	if not up:
		available = available_of(doc.name, lock=True)
		if amount > available:
			frappe.throw(
				_("It can be lowered by {0} at most: the rest is settled, or reserved by a document waiting for its approval or invoice.").format(
					frappe.bold(fmt_money(max(available, 0), currency=company_currency(doc.company)))
				),
				title=_("Above What Is Outstanding"),
			)
		if amount == flt(doc.outstanding_accrual) and not flt(doc.cleared_amount) and not flt(doc.released_amount):
			frappe.throw(_("This would leave nothing of it. An accrual that is not owed at all is released (Create, Release)."), title=_("Use a Release"))
	posting = frappe._dict(company=doc.company, posting_date=posting_date, name=doc.name)
	journal = make_reversal(posting, [(doc, amount)], _("Accrual {0} adjusted") + f": {reason.strip()}", add=up)
	frappe.get_doc(
		{
			"doctype": "Accrual Allocation",
			"accrual_register": doc.name,
			"company": doc.company,
			"allocation_type": "Adjustment",
			"status": "Active",
			"posting_date": posting_date,
			"journal_entry": journal.name,
			"allocated_amount": amount if up else -amount,
			"reason": reason.strip(),
		}
	).insert(ignore_permissions=True)
	refresh_balance(doc.name)
	return journal.name


def adjustment_cancelled(journal, method=None):
	"""on_cancel of a Journal Entry: an adjustment's, and the estimate is again what it was (refused when bills have used it)."""
	for name, register in frappe.get_all(
		"Accrual Allocation", {"journal_entry": journal.name, "allocation_type": "Adjustment", "status": "Active"}, ["name", "accrual_register"], as_list=True
	):
		frappe.get_doc("Accrual Allocation", name).update({"status": "Cancelled"}).save(ignore_permissions=True)
		if flt(refresh_balance(register)["outstanding_accrual"]) < reserved_of(register):
			frappe.throw(_("Accrual {0} is reserved for more than would be left of it.").format(frappe.bold(register)), title=_("In Use"))


def company_currency(company):
	return frappe.get_cached_value("Company", company, "default_currency")


@frappe.whitelist()
def history(register: str):
	"""A register's allocations, for its form."""
	frappe.get_doc("Accrual Register", register).check_permission("read")
	return frappe.get_all(
		"Accrual Allocation",
		{"accrual_register": register},
		["allocation_type", "status", "reference_doctype", "reference_name", "journal_entry", "allocated_amount", "actual_amount", "variance", "realization", "posting_date", "reason"],
		order_by="creation",
	)


@frappe.whitelist()
def releasable(register: str):
	"""An Accrual Release Request form's accrual: what it is, and what of it can be released."""
	doc = frappe.get_doc("Accrual Register", register)
	doc.check_permission("read")
	fields = ("company", "accrual_type", "service_name", "service_reference", "service_from", "service_to", "service_period", "cost_center", "branch")
	return {**{field: doc.get(field) for field in fields}, "available_amount": available_of(register)}


# ---- a service accrued again: what it is, taken from its last accrual


def branch_of(cost_center):
	"""The cost center's branch, where the site keeps it and there is one."""
	if not cost_center or not frappe.get_meta("Cost Center").has_field("custom_branch_name"):
		return None
	branch = frappe.db.get_value("Cost Center", cost_center, "custom_branch_name")
	return branch if branch and frappe.db.exists("Branch", branch) else None


def cost_center_of(branch):
	"""...and the other way round: the cost center a branch's expenses are on."""
	if not branch or not frappe.get_meta("Branch").has_field("cost_center"):
		return None
	return frappe.db.get_value("Branch", branch, "cost_center")


@frappe.whitelist()
def counterpart(branch: str | None = None, cost_center: str | None = None):
	"""A register form's branch or cost center chosen: the other one."""
	frappe.has_permission("Accrual Register", "create", throw=True)
	return {"cost_center": cost_center_of(branch)} if branch else {"branch": branch_of(cost_center)}


def services(company: str):
	"""Each service accrued before, by its name, as its last accrual has it: for the upload."""
	frappe.has_permission("Accrual Register", "read", throw=True)
	found = {}
	for row in frappe.get_list(
		"Accrual Register",
		filters={"company": company, "docstatus": 1, "service_name": ["is", "set"]},
		fields=["service_name", "accrual_type", "branch", "cost_center", "service_reference", "supplier", "service_period", "amount"],
		order_by="service_period desc, creation desc",
		limit_page_length=0,
	):
		found.setdefault((row.service_name, row.accrual_type, row.cost_center, row.service_reference), row)
	return sorted(found.values(), key=lambda row: row.service_name.lower())
