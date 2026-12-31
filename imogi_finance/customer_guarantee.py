# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""Customer Guarantee (CG): money received on the bank from a sender not known yet (plan-customer-guarantee.md). It is neither income
nor any customer's payment, so it waits on a liability account until its owner is found; the bank reconciles meanwhile.

CG Register: an incoming Bank Transaction not matched with a voucher (or cash handed over: fill_cash), booked by its journal (bank against the CG account of CG Settings)
and reconciled with it, in one database transaction (nothing here commits). One register at a time per bank transaction (active_key).
What may be the same money booked already (a payment synced from AutoExpert, a transfer, a journal) is looked for first, and a reason
asked to go on (similar_to). Once its owner is found: CG Clearing (cg_clearing.py). CG Activity: what happened, one line an event.
The ledger stays ERPNext's: its Journal Entry, its bank reconciliation."""

import re

import frappe
from frappe import _
from frappe.utils import add_days, cstr, flt, fmt_money, formatdate, getdate, now_datetime, today

from imogi_finance import accrual
from imogi_finance.cash_bank import closed_until, party_name

REGISTER = "CG Register"
EXISTING, CASH, BANK = "Existing Journal", "Cash", "Bank Transaction"
# how far apart, in days, the bank's date and a voucher's may be to be the same money
NEAR = 7
NEAR_ELSEWHERE = 3
# a name's words that tell nobody apart
TITLES = {"PT", "CV", "UD", "TBK", "BPK", "BAPAK", "IBU", "SDR"}


def settings(company):
	"""A company's CG Settings; everything off without them."""
	found = frappe.db.get_value("CG Settings", {"company": company}, ["enabled", "cg_account", "default_responsible", "aging_alert_days"], as_dict=True)
	return found or frappe._dict(enabled=0, cg_account=None, default_responsible=None, aging_alert_days=0)


def bank_status(bank_transaction):
	"""How far its bank transaction is matched, as it is now."""
	row = bank_transaction and frappe.db.get_value("Bank Transaction", bank_transaction, ["allocated_amount", "unallocated_amount"], as_dict=True)
	if not row:
		return None
	return "Reconciled" if flt(row.unallocated_amount) <= 0 else "Partially Reconciled" if flt(row.allocated_amount) else "Unreconciled"


def log(register, activity, amount, note=None, clearing=None):
	frappe.get_doc(
		{
			"doctype": "CG Activity",
			"activity_date": now_datetime(),
			"cg_register": register.name,
			"activity": activity,
			"amount": amount,
			"outstanding_amount": register.outstanding_amount,
			"sender_name": register.sender_name,
			"cg_clearing": clearing,
			"user": frappe.session.user,
			"note": note,
			"company": register.company,
		}
	).insert(ignore_permissions=True)


# ---- a document to choose, told in the list itself (user 2026-12-31: no other page opened to see which one it is)


def told(day, amount, *rest):
	"""What stands beside a name in a Link field's list: its date, its amount, then whatever else tells it apart. (document_view.js puts
	them in columns: the first two beside the name, the rest under it.)"""
	parts = (" ".join(cstr(part).split()) for part in rest)
	return " · ".join([formatdate(day) if day else "-", whole(amount), *dict.fromkeys(filter(None, parts))])


def whole(amount):
	return fmt_money(flt(amount), 0, "IDR")


def found_by(txt, *fields, amount=None):
	"""What is typed looked for in any of these fields, and as an amount ("2.000.000", "Rp 2000000")."""
	if not txt:
		return None
	digits = re.sub(r"[\s.]|^rp", "", re.sub(r",\d{0,2}$", "", txt.strip().lower()))
	return [[field, "like", f"%{txt}%"] for field in fields] + ([[amount, "=", flt(digits)]] if amount and digits.isdigit() else [])


# ---- the bank transaction it is taken from


def problem_of(bt, register=None):
	"""Why a bank transaction cannot become a CG (None: it can)."""
	name = frappe.bold(bt.name)
	if bt.docstatus != 1:
		return _("Bank Transaction {0} is not submitted.").format(name)
	if flt(bt.deposit) <= 0 or flt(bt.withdrawal) > 0:
		return _("Bank Transaction {0} is not money received.").format(name)
	taken = frappe.db.get_value(REGISTER, {"active_key": bt.name, "name": ["!=", register or ""]})
	if taken:
		return _("Bank Transaction {0} is on {1} already.").format(name, frappe.bold(taken))
	if flt(bt.unallocated_amount) <= 0:
		return _("Bank Transaction {0} is matched with a voucher already: this money is booked.").format(name)
	of = settings(bt.company)
	if not of.enabled or not of.cg_account:
		return _("Customer Guarantee is off for {0}: turn it on in CG Settings.").format(frappe.bold(bt.company))
	ledger = frappe.db.get_value("Bank Account", bt.bank_account, "account")
	if not ledger:
		return _("Bank Account {0} has no ledger account.").format(frappe.bold(bt.bank_account))
	if frappe.get_cached_value("Account", ledger, "account_currency") != accrual.company_currency(bt.company):
		return _("{0} is not in the company's currency: book this money by hand.").format(frappe.bold(bt.bank_account))
	return None


def values_of(bt):
	"""What a register takes from its bank transaction: what is still unmatched of it."""
	ledger = frappe.db.get_value("Bank Account", bt.bank_account, "account")
	return {
		"company": bt.company,
		"bank_account": bt.bank_account,
		"bank_ledger": ledger,
		"cg_account": settings(bt.company).cg_account,
		"currency": accrual.company_currency(bt.company),
		"transaction_date": bt.date,
		"posting_date": open_day(ledger, bt.company, bt.date),
		"original_amount": flt(bt.unallocated_amount),
		"outstanding_amount": flt(bt.unallocated_amount),
		"sender_name": cstr(bt.bank_party_name or party_name(bt.party)).strip()[:140] or None,
		"bank_reference": cstr(bt.reference_number or bt.transaction_id).strip()[:140] or None,
		"bank_description": bt.description,
	}


def open_day(ledger, company, date):
	"""(ledger: None for one with no daily report.) The day it is booked: the bank's, else the first one after what is closed (Cash Bank Daily Report, the books frozen)."""
	date = getdate(date)
	for until in (ledger and closed_until(ledger), frappe.db.get_value("Company", company, "accounts_frozen_till_date")):
		if until and date <= getdate(until):
			date = getdate(add_days(until, 1))
	return date


def home(company):
	"""{cost_center, branch}: the company's own, where money nobody claims is booked."""
	cost_center = frappe.get_cached_value("Company", company, "cost_center")
	return {"cost_center": cost_center, "branch": branch_of(cost_center)}


def branch_of(cost_center):
	if not cost_center:
		return None
	return accrual.branch_of(cost_center) or (
		frappe.db.get_value("Branch", {"cost_center": cost_center}) if frappe.get_meta("Branch").has_field("cost_center") else None
	)


def fill(doc):
	"""A draft as its bank transaction has it, whatever was sent."""
	from imogi_finance import cg_special

	if doc.source == EXISTING:
		cg_special.fill_existing(doc)
	elif doc.source == CASH:
		fill_cash(doc)
	else:
		if not doc.bank_transaction:
			frappe.throw(_("Choose the Bank Transaction."), frappe.MandatoryError)
		bt = frappe.get_doc("Bank Transaction", doc.bank_transaction)
		if problem := problem_of(bt, doc.name):
			frappe.throw(problem, title=_("Customer Guarantee"))
		doc.update(values_of(bt))
		doc.update({"active_key": bt.name, "journal_entry": None, "journal_row": None, "cash_account": None, "evidence": None})
	doc.update({"status": "Draft", "cleared_amount": 0, "reserved_amount": 0, "identification_status": "Unidentified"})
	doc.update(dict.fromkeys(("reversal_journal", "reversal_date", "reversal_reason", "reminded_on")))
	if not doc.cost_center:
		doc.cost_center = accrual.cost_center_of(doc.branch) or home(doc.company)["cost_center"]
	center = frappe.db.get_value("Cost Center", doc.cost_center, ["company", "is_group"], as_dict=True)
	if not center or center.company != doc.company or center.is_group:
		frappe.throw(_("{0} is not a cost center of {1} (a group: choose one under it).").format(frappe.bold(doc.cost_center), frappe.bold(doc.company)))
	doc.branch = branch_of(doc.cost_center) or doc.branch
	if doc.is_new() and not doc.assigned_to:
		doc.assigned_to = settings(doc.company).default_responsible


def fill_cash(doc):
	"""A draft of cash handed over by someone not known: typed in, as there is no bank's statement of it."""
	of = settings(doc.company)
	if not of.enabled or not of.cg_account:
		frappe.throw(_("Customer Guarantee is off for {0}: turn it on in CG Settings.").format(frappe.bold(doc.company)), title=_("Customer Guarantee"))
	account = doc.cash_account and frappe.db.get_value("Account", doc.cash_account, ["company", "account_type", "is_group", "disabled", "account_currency"], as_dict=True)
	if not account or account.company != doc.company or account.account_type != "Cash" or account.is_group or account.disabled or account.account_currency != accrual.company_currency(doc.company):
		frappe.throw(_("Choose the Cash Account of {0} that received it.").format(frappe.bold(doc.company)), title=_("Cash Account"))
	if flt(doc.original_amount) <= 0:
		frappe.throw(_("Original Amount must be above zero."))
	if not doc.transaction_date or getdate(doc.transaction_date) > getdate(today()):
		frappe.throw(_("Give the day the cash was received, not one to come."), title=_("Transaction Date"))
	doc.update(
		{
			"bank_transaction": None,
			"bank_account": None,
			"journal_entry": None,
			"journal_row": None,
			"active_key": None,
			"bank_ledger": doc.cash_account,
			"cg_account": of.cg_account,
			"currency": accrual.company_currency(doc.company),
			"posting_date": open_day(doc.cash_account, doc.company, doc.transaction_date),
			"outstanding_amount": doc.original_amount,
		}
	)


def lock(doc):
	"""Its bank transaction held until this is done, and checked as last committed: two at once do not both book it."""
	if doc.source == EXISTING:
		from imogi_finance import cg_special

		return cg_special.lock_existing(doc)
	if doc.source == CASH:
		return
	bt = frappe.db.get_value("Bank Transaction", doc.bank_transaction, ["docstatus", "unallocated_amount"], as_dict=True, for_update=True)
	if bt.docstatus != 1 or flt(bt.unallocated_amount, 2) != flt(doc.original_amount, 2):
		frappe.throw(_("Bank Transaction {0} changed meanwhile: open this again.").format(frappe.bold(doc.bank_transaction)), title=_("Customer Guarantee"))


# ---- booked, and undone


def receive(doc):
	"""Submitted: its journal posted, the bank transaction reconciled with it. (An existing journal's: both were done before.)"""
	if doc.source == EXISTING:
		return log(doc, "Received", doc.original_amount, doc.journal_entry)
	journal = make_journal(doc)
	doc.db_set("journal_entry", journal.name)
	if doc.source == CASH:
		return log(doc, "Received", doc.original_amount, doc.proceed_reason)
	bt = frappe.get_doc("Bank Transaction", doc.bank_transaction, for_update=True)
	# (a voucher made for it: undone in the Bank Reconciliation Tool, ERPNext cancels the voucher, which this register refuses)
	bt.add_payment_entries([{"payment_doctype": "Journal Entry", "payment_name": journal.name}], is_new_voucher=True)
	bt.flags.ignore_permissions = True
	bt.save()
	matched = sum(flt(row.allocated_amount) for row in bt.payment_entries if row.payment_entry == journal.name)
	if flt(matched - doc.original_amount, 2):
		frappe.throw(_("Bank Transaction {0} could not be reconciled with the journal of {1}.").format(frappe.bold(bt.name), frappe.bold(doc.name)))
	log(doc, "Received", doc.original_amount, doc.proceed_reason)


def make_journal(doc):
	remark = " · ".join(filter(None, [f"Customer Guarantee {doc.name}", doc.sender_name]))
	journal = frappe.new_doc("Journal Entry")
	journal.update(
		{
			"voucher_type": "Cash Entry" if doc.source == CASH else "Bank Entry",
			"company": doc.company,
			"posting_date": doc.posting_date,
			"cheque_no": doc.bank_reference or doc.bank_transaction or doc.name,
			"cheque_date": doc.transaction_date,
			"cg_register": doc.name,
			"user_remark": remark,
		}
	)
	# (the site's own branch field on the journal, by which it is numbered)
	for field in ("custom_otobitz_branch", "branch"):
		if doc.branch and journal.meta.has_field(field):
			journal.set(field, doc.branch)
	shared = {"cost_center": doc.cost_center, "user_remark": remark}
	journal.append("accounts", {"account": doc.bank_ledger, "bank_account": doc.bank_account, "debit_in_account_currency": doc.original_amount, **shared})
	journal.append("accounts", {"account": doc.cg_account, "credit_in_account_currency": doc.original_amount, **shared})
	journal.insert()
	journal.submit()
	return journal


def undo(doc):
	"""Cancelled: the bank transaction open again, the journal cancelled with it (a closed day refuses it). An existing journal stays."""
	if doc.source == EXISTING:
		return
	if doc.source != CASH:
		detach(doc)
	if frappe.db.get_value("Journal Entry", doc.journal_entry, "docstatus") == 1:
		journal = frappe.get_doc("Journal Entry", doc.journal_entry)
		journal.flags.ignore_links = True
		journal.cancel()


def detach(doc):
	"""Its bank transaction matched with nothing again."""
	bt = frappe.get_doc("Bank Transaction", doc.bank_transaction, for_update=True)
	rows = [row for row in bt.payment_entries if row.payment_document == "Journal Entry" and row.payment_entry == doc.journal_entry]
	for row in rows:
		bt.remove_payment_entry(row)
	if rows:
		bt.flags.ignore_permissions = True
		bt.save()


# ---- the same money, booked already?


def similar_to(doc):
	"""[{doctype, name, date, what, why}]: vouchers of the same amount near its date, not matched with the bank yet, and the same line of
	the statement brought in twice."""
	amount, date = flt(doc.original_amount), getdate(doc.transaction_date)
	near = lambda days: ["between", [add_days(date, -days), add_days(date, days)]]
	found = []

	def add(doctype, name, date, what, why):
		found.append({"doctype": doctype, "name": name, "date": date, "what": what or "", "why": why})

	fields = ["name", "posting_date", "party", "party_name", "paid_from", "paid_to", "payment_type"]
	same = {"docstatus": 1, "company": doc.company, "payment_type": ["in", ["Receive", "Internal Transfer"]], "received_amount": amount, "clearance_date": ["is", "not set"]}
	for row in frappe.get_all("Payment Entry", {**same, "paid_to": doc.bank_ledger, "posting_date": near(NEAR)}, fields, order_by="posting_date"):
		add("Payment Entry", row.name, row.posting_date, row.party_name or row.party or row.paid_from, _("Nilai sama di rekening ini, belum dicocokkan"))
	# (a payment put on another bank by mistake: a mode of payment with the wrong account)
	# (cash is not on a bank's account, nor on its statement)
	others = [] if doc.source == CASH else frappe.get_all("Account", {"company": doc.company, "account_type": "Bank", "is_group": 0, "name": ["!=", doc.bank_ledger]}, pluck="name")
	for row in frappe.get_all("Payment Entry", {**same, "payment_type": "Receive", "paid_to": ["in", others or [""]], "posting_date": near(NEAR_ELSEWHERE)}, fields, order_by="posting_date"):
		add("Payment Entry", row.name, row.posting_date, row.party_name or row.party, _("Nilai sama, tapi masuk ke {0}").format(row.paid_to))

	journal, line = frappe.qb.DocType("Journal Entry"), frappe.qb.DocType("Journal Entry Account")
	rows = (
		frappe.qb.from_(line)
		.join(journal)
		.on(journal.name == line.parent)
		.select(journal.name, journal.posting_date, journal.user_remark)
		.distinct()
		.where((journal.docstatus == 1) & (journal.company == doc.company) & journal.clearance_date.isnull())
		.where((line.account == doc.bank_ledger) & (line.debit_in_account_currency == amount))
		.where(journal.posting_date[add_days(date, -NEAR) : add_days(date, NEAR)])
		.run(as_dict=True)
	)
	for row in rows:
		add("Journal Entry", row.name, row.posting_date, row.user_remark, _("Nilai sama di rekening ini, belum dicocokkan"))

	invoice, paid = frappe.qb.DocType("Sales Invoice"), frappe.qb.DocType("Sales Invoice Payment")
	rows = (
		frappe.qb.from_(paid)
		.join(invoice)
		.on((invoice.name == paid.parent) & (paid.parenttype == "Sales Invoice"))
		.select(invoice.name, invoice.posting_date, invoice.customer_name)
		.distinct()
		.where((invoice.docstatus == 1) & (invoice.company == doc.company) & (invoice.is_pos == 1) & paid.clearance_date.isnull())
		.where((paid.account == doc.bank_ledger) & (paid.amount == amount))
		.where(invoice.posting_date[add_days(date, -NEAR) : add_days(date, NEAR)])
		.run(as_dict=True)
	)
	for row in rows:
		add("Sales Invoice", row.name, row.posting_date, row.customer_name, _("Dibayar di kasir dengan nilai sama, belum dicocokkan"))

	if doc.source == CASH:
		return found
	twins = {"docstatus": 1, "name": ["!=", doc.bank_transaction], "bank_account": doc.bank_account, "date": date, "deposit": amount}
	for row in frappe.get_all("Bank Transaction", twins, ["name", "date", "description", "reference_number", "bank_party_name"]):
		if (row.description and row.description == doc.bank_description) or (row.reference_number and row.reference_number == doc.bank_reference):
			add("Bank Transaction", row.name, row.date, row.bank_party_name or row.description, _("Baris mutasi yang sama, mungkin terimpor dua kali"))
	return found


def words(text):
	return " ".join(word for word in re.sub(r"[^A-Z0-9]+", " ", cstr(text).upper()).split() if word not in TITLES)


def told_by(doc, rows):
	"""The invoices among these the bank's own text tells of: {name: "number" or "customer"}."""
	text = f" {words(' '.join(filter(None, [doc.sender_name, doc.bank_reference, doc.bank_description])))} "
	sender = words(doc.sender_name)
	found = {}
	for row in rows:
		customer = words(row.customer_name)
		if any(f" {words(number)} " in text for number in (row.name, row.get("custom_otobitz_wo_number")) if words(number)):
			found[row.name] = "number"
		# (or a name the bank cut short)
		elif (len(customer) >= 5 and f" {customer} " in text) or (len(sender) >= 8 and customer.startswith(sender)):
			found[row.name] = "customer"
	return found


def unpaid_invoices(company, **conditions):
	order = ["custom_otobitz_wo_number"] if frappe.get_meta("Sales Invoice").has_field("custom_otobitz_wo_number") else []
	return frappe.get_all(
		"Sales Invoice",
		{"docstatus": 1, "company": company, "is_return": 0, "outstanding_amount": [">", 0], **conditions},
		["name", "customer", "customer_name", "posting_date", "outstanding_amount", *order],
		order_by="posting_date desc",
		limit=5000,
	)


def known_owner(doc):
	"""The open invoices this money most likely pays: of its very amount, their number or customer in the bank's own text. Then it is a
	payment, not a CG."""
	rows = unpaid_invoices(doc.company, outstanding_amount=flt(doc.original_amount))
	told = told_by(doc, rows)
	return [{"doctype": "Sales Invoice", "name": row.name, "what": row.customer_name} for row in rows if row.name in told]


def suggestions(doc, limit=8):
	"""A submitted register's form: the invoices its money may pay, the strongest first. Strong: told of by the bank's text and of its very
	amount, or by their number; one of the two alone, a maybe."""
	amount = flt(flt(doc.outstanding_amount) - flt(doc.reserved_amount), 2)
	rows = unpaid_invoices(doc.company)
	told = told_by(doc, rows)
	found = []
	for row in rows:
		same, how = flt(row.outstanding_amount, 2) == amount, told.get(row.name)
		if not same and not how:
			continue
		why = [how == "number" and _("nomornya ada di mutasi"), how == "customer" and _("nama customer cocok"), same and _("nilainya sama")]
		found.append(
			{"doctype": "Sales Invoice", "name": row.name, "customer": row.customer, "what": row.customer_name, "amount": row.outstanding_amount, "clearing_type": "Invoice",
				"strong": bool(how == "number" or (how and same)), "why": ", ".join(filter(None, why)).capitalize(), "rank": (how == "number") * 4 + bool(how) * 2 + same}
		)  # fmt: skip
	# (all of it still there: the company's own transfer)
	if not flt(doc.cleared_amount) and not flt(doc.reserved_amount):
		from imogi_finance import cg_special

		for row in cg_special.transfers(doc):
			same_day = getdate(row["date"]) == getdate(doc.transaction_date)
			found.append({**row, "customer": None, "clearing_type": "Internal Transfer", "strong": same_day, "why": _("Transfer antar rekening, nilainya sama{0}").format(_(", harinya sama") if same_day else ""), "rank": 3 if same_day else 1})
	return sorted(found, key=lambda row: -row["rank"])[:limit]


# ---- the forms


def transaction_onload(doc, method=None):
	"""A Bank Transaction's form: whether Create > Customer Guarantee is offered."""
	doc.set_onload("cg_candidate", bool(doc.docstatus == 1 and flt(doc.deposit) > 0 and frappe.has_permission(REGISTER, "create") and not problem_of(doc)))


@frappe.whitelist()
def describe(bank_transaction: str, register: str | None = None):
	"""A register form's bank transaction chosen: {problem} or {values, similar, known, defaults}."""
	frappe.has_permission(REGISTER, "read", throw=True)
	bt = frappe.get_doc("Bank Transaction", bank_transaction)
	bt.check_permission("read")
	if problem := problem_of(bt, register):
		return {"problem": problem}
	values = values_of(bt)
	doc = frappe._dict(values, bank_transaction=bt.name)
	return {
		"values": values,
		"similar": similar_to(doc),
		"known": known_owner(doc),
		"defaults": {**home(bt.company), "assigned_to": settings(bt.company).default_responsible},
	}


@frappe.whitelist()
def describe_cash(company: str, cash_account: str | None = None, original_amount: float = 0, transaction_date: str | None = None):
	"""A register form's cash typed in: what may be the same money, and its defaults."""
	frappe.has_permission(REGISTER, "create", throw=True)
	doc = frappe._dict(source=CASH, company=company, bank_ledger=cash_account, original_amount=flt(original_amount), transaction_date=transaction_date)
	return {
		"similar": similar_to(doc) if cash_account and doc.original_amount > 0 and transaction_date else [],
		"known": [],
		"defaults": {**home(company), "assigned_to": settings(company).default_responsible},
	}


@frappe.whitelist()
def counterpart(branch: str | None = None, cost_center: str | None = None):
	"""A register form's branch or cost center chosen: the other one."""
	frappe.has_permission(REGISTER, "create", throw=True)
	return {"cost_center": accrual.cost_center_of(branch)} if branch else {"branch": branch_of(cost_center)}


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def transaction_query(doctype, txt, searchfield, start, page_len, filters):
	"""The bank transactions to choose from: money received, not matched, not on a register."""
	taken = frappe.get_all(REGISTER, {"active_key": ["is", "set"]}, pluck="active_key")
	rows = frappe.get_list(
		"Bank Transaction",
		filters=[["docstatus", "=", 1], ["deposit", ">", 0], ["unallocated_amount", ">", 0], *([["name", "not in", taken]] if taken else [])],
		or_filters=found_by(txt, "name", "bank_party_name", "description", "reference_number", amount="unallocated_amount"),
		fields=["name", "date", "unallocated_amount", "bank_party_name", "description", "bank_account"],
		order_by="date desc, creation desc",
		limit_start=start,
		limit_page_length=page_len,
	)
	return [(row.name, told(row.date, row.unallocated_amount, row.bank_party_name, row.description, row.bank_account)) for row in rows]
