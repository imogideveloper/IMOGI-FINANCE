# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""CG Clearings that are no customer's payment (cg_clearing.py; plan-customer-guarantee.md), and what is done to a Customer Guarantee
later on.

- Other Receipt: to one of the accounts CG Settings allows (bank interest...). By the Approval Setting's CG Clearing line, then its journal.
- Internal Transfer: the company's own money, from another of its banks, always all of it. Booked already by a Payment Entry: the journal
  takes back what the register booked twice. Not booked yet: against the bank it left, whose withdrawal is reconciled with it. Approved as
  above.
- Refund: a Payment Voucher out of a bank, against the CG account. Approved there (its Payment Voucher rules), not twice; the money is the
  register's until the voucher is posted.
From Submit to posted, its amount is reserved on the register.

Reverse: a register or clearing whose day is closed (Cash Bank Daily Report, the books frozen) is not cancelled; a journal dated today takes
it back. Remind: a register open too long, its Assigned To told on the bell. Existing Journal: a balance booked before CG was used,
registered from its journal's line, and no journal made."""

import frappe
from frappe import _
from frappe.utils import add_days, cint, cstr, date_diff, flt, getdate, today

from imogi_finance import accrual, approval, cg_clearing, payment_state
from imogi_finance import customer_guarantee as cg

OTHER, TRANSFER, REFUND = "Other Receipt", "Internal Transfer", "Refund"
SPECIAL = (OTHER, TRANSFER, REFUND)
VOUCHER = "Administrative Payment Voucher"
# what each asks for, and only it
OWN_FIELDS = {OTHER: ("target_account", "cost_center"), TRANSFER: ("existing_transfer", "transfer_out"), REFUND: ("paid_from", "recipient_name", "recipient_bank", "recipient_account_no")}
# while one of these, its amount is reserved on its register
WAITING = ("Pending Approval", "Approved", "Waiting for Payment")
REMIND_EVERY = 7
REFUND_REASON = "Refund ke Customer"


# ---- a clearing checked


def clear_fields(doc):
	"""What the other types ask for, emptied."""
	for kind, fields in OWN_FIELDS.items():
		if kind != doc.clearing_type:
			for field in fields:
				doc.set(field, None)


def fill(doc, register):
	doc.update({"customer": None, "customer_receipt": None, "sales_order": None, "has_receipt": 0, "receivable_account": None, "allocated_total": 0, "deduction_total": 0, "duplicate_of": None, "proceed_reason": None})
	doc.set("invoices", [])
	doc.set("deductions", [])
	if not (doc.reason or "").strip():
		frappe.throw(_("Give the Reason: its approver reads it."), frappe.MandatoryError)
	{OTHER: check_other, TRANSFER: check_transfer, REFUND: check_refund}[doc.clearing_type](doc, register)


def check_other(doc, register):
	if not doc.target_account:
		frappe.throw(_("Choose the Target Account."), frappe.MandatoryError)
	if doc.cost_center:
		center = frappe.db.get_value("Cost Center", doc.cost_center, ["company", "is_group"], as_dict=True)
		if center.company != doc.company or center.is_group:
			frappe.throw(_("{0} is not a cost center of {1} (a group: choose one under it).").format(frappe.bold(doc.cost_center), frappe.bold(doc.company)))
	if doc.target_account not in allowed_accounts(doc.company):
		frappe.throw(_("{0} is not among the Allowed Accounts of CG Settings.").format(frappe.bold(doc.target_account)), title=_("Target Account"))


def check_transfer(doc, register):
	if bool(doc.existing_transfer) == bool(doc.transfer_out):
		frappe.throw(_("Choose one: Existing Transfer (booked already), or Transfer Out (the withdrawal, not booked yet)."), title=_("Internal Transfer"))
	if flt(register.cleared_amount) or flt(register.reserved_amount):
		frappe.throw(_("Part of {0} is cleared already: a transfer is all of it.").format(frappe.bold(register.name)), title=_("Internal Transfer"))
	if not register.bank_ledger:
		frappe.throw(_("{0} has no bank account.").format(frappe.bold(register.name)))
	doc.clearing_amount = flt(register.original_amount)
	problem = transfer_problem(doc, register)
	if problem:
		frappe.throw(problem, title=_("Internal Transfer"))


def transfer_problem(doc, register, lock=False):
	"""Why its transfer is not this money (None: it is). Locked when posted: matched meanwhile, it is refused."""
	field, name = ("existing_transfer", doc.existing_transfer) if doc.existing_transfer else ("transfer_out", doc.transfer_out)
	taken = frappe.db.get_value(cg_clearing.CLEARING, {field: name, "docstatus": 1, "status": ["not in", ["Rejected", "Reversed"]], "name": ["!=", doc.name or ""]})
	if taken:
		return _("{0} is on {1} already.").format(frappe.bold(name), frappe.bold(taken))
	if doc.existing_transfer:
		row = frappe.db.get_value("Payment Entry", name, ["docstatus", "payment_type", "company", "paid_to", "received_amount", "clearance_date"], as_dict=True, for_update=lock)
		if row.docstatus != 1 or row.payment_type != "Internal Transfer" or row.company != doc.company or row.paid_to != register.bank_ledger:
			return _("{0} is not a submitted transfer to {1}.").format(frappe.bold(name), frappe.bold(register.bank_ledger))
		if row.clearance_date:
			return _("{0} is matched with the bank already: it is another money.").format(frappe.bold(name))
		amount = row.received_amount
	else:
		row = frappe.db.get_value("Bank Transaction", name, ["docstatus", "company", "bank_account", "deposit", "withdrawal", "unallocated_amount"], as_dict=True, for_update=lock)
		if row.docstatus != 1 or row.company != doc.company or flt(row.withdrawal) <= 0 or flt(row.deposit) > 0 or row.bank_account == register.bank_account:
			return _("{0} is not money out of another bank account of {1}.").format(frappe.bold(name), frappe.bold(doc.company))
		if flt(row.unallocated_amount - row.withdrawal, 2):
			return _("{0} is matched with a voucher already.").format(frappe.bold(name))
		if not origin_ledger(name):
			return _("Bank Account {0} has no ledger account.").format(frappe.bold(row.bank_account))
		amount = row.withdrawal
	if flt(amount - register.original_amount, 2):
		return _("{0} is of {1}, the money received {2}.").format(frappe.bold(name), cg_clearing.money(doc, amount), cg_clearing.money(doc, register.original_amount))
	return None


def check_refund(doc, register):
	for field in OWN_FIELDS[REFUND]:
		doc.set(field, (doc.get(field) or "").strip() or None)
		if not doc.get(field):
			frappe.throw(_("Give the {0}.").format(_(doc.meta.get_label(field))), frappe.MandatoryError)
	account = frappe.db.get_value("Account", doc.paid_from, ["company", "account_type", "is_group", "disabled"], as_dict=True)
	if account.company != doc.company or account.account_type != "Bank" or account.is_group or account.disabled:
		frappe.throw(_("{0} is not a bank account of {1}.").format(frappe.bold(doc.paid_from), frappe.bold(doc.company)))


def refund_reason(company):
	"""The Payment Voucher Reason of a refund: CG Settings', else the one this app ships for it, made again where it is gone."""
	name = frappe.db.get_value("CG Settings", {"company": company}, "refund_reason") or REFUND_REASON
	if not frappe.db.exists("Payment Voucher Reason", name):
		frappe.get_doc({"doctype": "Payment Voucher Reason", "reason": name, "direction": "Pay", "requires_attachment": 1}).insert(ignore_permissions=True)
	return name


def allowed_accounts(company):
	return frappe.get_all("CG Settings Account", {"parenttype": "CG Settings", "parent": company}, pluck="account", order_by="idx")


def origin_ledger(bank_transaction):
	return frappe.db.get_value("Bank Account", frappe.db.get_value("Bank Transaction", bank_transaction, "bank_account"), "account")


# ---- submitted: asked, then posted


def ask(doc):
	"""before_submit: its evidence there, its approvers asked."""
	if not doc.evidence and not frappe.db.exists("File", {"attached_to_doctype": doc.doctype, "attached_to_name": doc.name}):
		frappe.throw(_("Attach what confirms it (Evidence) before submitting."), title=_("Attachment Required"))
	if doc.clearing_type == REFUND:
		doc.status = "Waiting for Payment"
	else:
		approval.start_single(doc, approval.CG, flt(doc.clearing_amount))


def asked(doc):
	"""on_submit: its amount reserved; a refund's voucher made; what no approver is asked for, posted."""
	register = cg_clearing.move(doc.cg_register, reserved=flt(doc.clearing_amount))
	cg.log(register, "Requested", doc.clearing_amount, describe(doc), doc.name)
	if doc.clearing_type == REFUND:
		doc.db_set("payment_voucher", make_voucher(doc).name)
	elif doc.status == "Approved":
		post(doc)


def post(doc):
	"""Approved: its journal, on its date or the first open day after it."""
	register = frappe.get_doc(cg.REGISTER, doc.cg_register)
	if doc.clearing_type == TRANSFER and (problem := transfer_problem(doc, register, lock=True)):
		frappe.throw(problem, title=_("Internal Transfer"))
	day = first_open_day(ledgers_of(doc, register), doc.company, doc.posting_date)
	journal = make_journal(doc, register, day)
	doc.db_set({"journal_entry": journal.name, "status": "Posted", "posting_date": day})
	if doc.existing_transfer:
		# (the transfer and this journal make up for each other: both done with, as far as the bank goes)
		for doctype, name in (("Payment Entry", doc.existing_transfer), ("Journal Entry", journal.name)):
			frappe.db.set_value(doctype, name, "clearance_date", register.transaction_date)
	elif doc.transfer_out:
		match(doc.transfer_out, journal.name, doc.clearing_amount)
	amount = flt(doc.clearing_amount)
	cg.log(cg_clearing.move(doc.cg_register, cleared=amount, reserved=-amount), "Cleared", amount, describe(doc), doc.name)


def make_journal(doc, register, day):
	"""The CG account against where the money belongs. Its approver may have no right to journals: the clearing is what was authorised."""
	other = doc.target_account or (register.bank_ledger if doc.existing_transfer else origin_ledger(doc.transfer_out))
	remark = " · ".join(filter(None, [f"Customer Guarantee {doc.cg_register}", doc.name, doc.reason]))
	journal = frappe.new_doc("Journal Entry")
	journal.update(
		{
			"voucher_type": "Journal Entry" if doc.clearing_type == OTHER else "Bank Entry",
			"company": doc.company,
			"posting_date": day,
			"cheque_no": register.bank_reference or register.bank_transaction or register.name,
			"cheque_date": register.transaction_date,
			"cg_clearing": doc.name,
			"user_remark": remark,
		}
	)
	for field in (cg_clearing.BRANCH_FIELD, "branch"):
		if doc.branch and journal.meta.has_field(field):
			journal.set(field, doc.branch)
	shared = {"cost_center": doc.cost_center, "user_remark": remark}
	journal.append("accounts", {"account": doc.cg_account, "debit_in_account_currency": doc.clearing_amount, **shared})
	journal.append("accounts", {"account": other, "credit_in_account_currency": doc.clearing_amount, **shared})
	journal.flags.ignore_permissions = True
	journal.insert()
	journal.submit()
	return journal


def match(bank_transaction, journal, amount):
	bt = frappe.get_doc("Bank Transaction", bank_transaction, for_update=True)
	bt.add_payment_entries([{"payment_doctype": "Journal Entry", "payment_name": journal}], is_new_voucher=True)
	bt.flags.ignore_permissions = True
	bt.save()
	if flt(sum(flt(row.allocated_amount) for row in bt.payment_entries if row.payment_entry == journal) - flt(amount), 2):
		frappe.throw(_("Bank Transaction {0} could not be reconciled with its journal.").format(frappe.bold(bank_transaction)))


def unmatch(bank_transaction, journal):
	bt = frappe.get_doc("Bank Transaction", bank_transaction, for_update=True)
	rows = [row for row in bt.payment_entries if row.payment_document == "Journal Entry" and row.payment_entry == journal]
	for row in rows:
		bt.remove_payment_entry(row)
	if rows:
		bt.flags.ignore_permissions = True
		bt.save()


def rejected(doc):
	amount = flt(doc.clearing_amount)
	cg.log(cg_clearing.move(doc.cg_register, reserved=-amount), "Rejected", amount, " · ".join(filter(None, [describe(doc), doc.rejection_reason])), doc.name)


def describe(doc):
	what = {OTHER: doc.target_account, TRANSFER: doc.existing_transfer or doc.transfer_out, REFUND: doc.recipient_name}[doc.clearing_type]
	return " · ".join(filter(None, [_(doc.clearing_type), what, doc.reason]))


# ---- a refund's Payment Voucher


def make_voucher(doc):
	voucher = frappe.get_doc(
		{
			"doctype": VOUCHER,
			"company": doc.company,
			"direction": "Pay",
			"bank_account": doc.paid_from,
			"posting_date": max(getdate(doc.posting_date), getdate(today())),
			"requested_by": frappe.session.user,
			"reason": refund_reason(doc.company),
			"justification": _("Refund {0} ({1}) ke {2}, {3} {4}. {5}").format(doc.name, doc.cg_register, doc.recipient_name, doc.recipient_bank, doc.recipient_account_no, doc.reason),
			"items": [{"account": doc.cg_account, "cost_center": doc.cost_center, "amount": doc.clearing_amount}],
			"cg_clearing": doc.name,
		}
	).insert()
	# (its evidence with it: the voucher's reason may ask for one, and its approver looks at it)
	files = frappe.get_all("File", {"attached_to_doctype": doc.doctype, "attached_to_name": doc.name}, ["file_name", "file_url", "is_private"])
	for file in files or ([{"file_name": doc.evidence.rsplit("/", 1)[-1], "file_url": doc.evidence, "is_private": cint(doc.evidence.startswith("/private/"))}] if doc.evidence else []):
		frappe.get_doc({"doctype": "File", **file, "attached_to_doctype": VOUCHER, "attached_to_name": voucher.name}).insert(ignore_permissions=True)
	voucher.submit()
	return voucher


def of_voucher(voucher, *statuses):
	"""The clearing this voucher refunds, in one of these states (None: not a refund's, or not its voucher any more)."""
	name = voucher.get("cg_clearing")
	if not name:
		return None
	doc = frappe.get_doc(cg_clearing.CLEARING, name)
	return doc if doc.docstatus == 1 and doc.payment_voucher == voucher.name and doc.status in statuses else None


def voucher_posted(voucher):
	if doc := of_voucher(voucher, "Waiting for Payment"):
		amount = flt(doc.clearing_amount)
		doc.db_set({"status": "Posted", "journal_entry": voucher.journal_entry, "posting_date": voucher.posting_date}, notify=True)
		frappe.db.set_value("Journal Entry", voucher.journal_entry, "cg_clearing", doc.name)
		cg.log(cg_clearing.move(doc.cg_register, cleared=amount, reserved=-amount), "Cleared", amount, describe(doc), doc.name)


def voucher_unposted(voucher):
	"""The voucher's journal cancelled alone: approved still, to be posted again."""
	if doc := of_voucher(voucher, "Posted"):
		amount = flt(doc.clearing_amount)
		doc.db_set({"status": "Waiting for Payment", "journal_entry": None}, notify=True)
		cg.log(cg_clearing.move(doc.cg_register, cleared=-amount, reserved=amount), "Clearing Cancelled", amount, describe(doc), doc.name)


def voucher_rejected(voucher):
	if doc := of_voucher(voucher, "Waiting for Payment"):
		doc.db_set({"status": "Rejected", "rejected_by": voucher.rejected_by, "rejected_on": voucher.rejected_on, "rejection_reason": voucher.rejection_reason}, notify=True)
		rejected(doc)


# ---- cancelled


def cancel(doc):
	"""before_cancel: its voucher or journal cancelled with it, its transfer as before."""
	if doc.payment_voucher and frappe.db.get_value(VOUCHER, doc.payment_voucher, "docstatus") == 1:
		voucher = frappe.get_doc(VOUCHER, doc.payment_voucher)
		voucher.flags.ignore_links = True
		voucher.cancel()
	elif doc.status == "Posted":
		release_transfer(doc)
		if frappe.db.get_value("Journal Entry", doc.journal_entry, "docstatus") == 1:
			journal = frappe.get_doc("Journal Entry", doc.journal_entry)
			journal.flags.ignore_links = True
			journal.cancel()


def release_transfer(doc):
	if doc.existing_transfer:
		frappe.db.set_value("Payment Entry", doc.existing_transfer, "clearance_date", None)
	elif doc.transfer_out:
		unmatch(doc.transfer_out, doc.journal_entry)


# ---- a closed day: reversed


def ledgers_of(doc, register):
	"""The bank ledgers a clearing's journal is on."""
	if doc.clearing_type != TRANSFER:
		return []
	return [register.bank_ledger] if doc.existing_transfer else [origin_ledger(doc.transfer_out)]


def first_open_day(ledgers, company, date):
	date = getdate(date)
	for ledger in ledgers or [None]:
		date = max(date, cg.open_day(ledger, company, date))
	return date


def is_closed(doc):
	"""Whether its posting day is closed: reversed then, not cancelled. (A refund's journal is its voucher's.)"""
	if doc.docstatus != 1:
		return False
	if doc.doctype == cg.REGISTER:
		return doc.source != cg.EXISTING and doc.status == "Open" and first_open_day([doc.bank_ledger], doc.company, doc.posting_date) != getdate(doc.posting_date)
	if doc.status != "Posted" or doc.clearing_type == REFUND:
		return False
	return first_open_day(ledgers_of(doc, frappe.get_doc(cg.REGISTER, doc.cg_register)), doc.company, doc.posting_date) != getdate(doc.posting_date)


def check_reversible(doc, reason):
	doc.check_permission("cancel")
	if not (reason or "").strip():
		frappe.throw(_("Give the reason."), frappe.MandatoryError)
	if not is_closed(doc):
		frappe.throw(_("{0} is on an open day, or not posted: cancel it instead.").format(frappe.bold(doc.name)), title=_("Reverse"))


def reverse_register(doc, reason):
	"""The register's journal taken back today, its bank transaction open again."""
	frappe.db.get_value(cg.REGISTER, doc.name, "name", for_update=True)
	doc.reload()
	check_reversible(doc, reason)
	if flt(doc.cleared_amount) or flt(doc.reserved_amount):
		frappe.throw(_("Part of {0} is cleared or asked for already: reverse that first.").format(frappe.bold(doc.name)), title=_("In Use"))
	day = first_open_day([doc.bank_ledger], doc.company, today())
	if doc.source == cg.BANK:
		unmatch(doc.bank_transaction, doc.journal_entry)
	back = reverse_journal(doc.journal_entry, day, _("Reversal of {0}: {1}").format(doc.name, reason))
	clear_both(doc.journal_entry, back.name, day)
	doc.db_set({"status": "Reversed", "outstanding_amount": 0, "active_key": None, "reversal_journal": back.name, "reversal_date": day, "reversal_reason": reason.strip()}, notify=True)
	cg.log(doc, "CG Reversed", doc.original_amount, reason.strip())


def reverse_clearing(doc, reason):
	"""The clearing taken back today: its money on the register again from today."""
	frappe.db.get_value(cg_clearing.CLEARING, doc.name, "name", for_update=True)
	doc.reload()
	check_reversible(doc, reason)
	register = frappe.get_doc(cg.REGISTER, doc.cg_register)
	day = first_open_day(ledgers_of(doc, register), doc.company, today())
	remark = _("Reversal of {0}: {1}").format(doc.name, reason)
	if doc.payment_entry:
		back = reverse_payment(doc, day, remark)
	else:
		release_transfer(doc)
		back = reverse_journal(doc.journal_entry, day, remark)
		if doc.clearing_type == TRANSFER:
			clear_both(doc.journal_entry, back.name, day)
	doc.db_set({"status": "Reversed", "reversal_journal": back.name, "reversal_date": day, "reversal_reason": reason.strip()}, notify=True)
	cg.log(cg_clearing.move(doc.cg_register, cleared=-flt(doc.clearing_amount)), "Clearing Reversed", doc.clearing_amount, reason.strip(), doc.name)


def clear_both(journal, back, day):
	"""A journal and the one taking it back: neither is waited for on the bank's statement."""
	for name in (journal, back):
		frappe.db.set_value("Journal Entry", name, "clearance_date", day)


def reverse_journal(name, day, remark):
	from erpnext.accounts.doctype.journal_entry.journal_entry import make_reverse_journal_entry

	back = make_reverse_journal_entry(name)
	source = frappe.get_doc("Journal Entry", name)
	back.update({"posting_date": day, "user_remark": remark, "clearance_date": None, "cg_register": source.get("cg_register"), "cg_clearing": source.get("cg_clearing")})
	for field in (cg_clearing.BRANCH_FIELD, "branch"):
		if back.meta.has_field(field):
			back.set(field, source.get(field))
	back.flags.ignore_permissions = True
	back.insert()
	back.submit()
	return back


def reverse_payment(doc, day, remark):
	"""A payment on a closed day stays: taken off its invoices (ERPNext's Unreconcile Payment), they are owed again, and what is then an
	advance of the customer goes back to the CG account, its deductions with it."""
	payment = frappe.get_doc("Payment Entry", doc.payment_entry)
	if payment.references:
		off = frappe.new_doc("Unreconcile Payment")
		off.update({"company": doc.company, "voucher_type": "Payment Entry", "voucher_no": payment.name})
		off.add_references()
		if off.allocations:
			off.flags.ignore_permissions = True
			off.insert()
			off.submit()
	# (owed again: no longer Paid)
	for row in doc.invoices:
		payment_state.recompute_payment_state("Sales Invoice", row.sales_invoice)
	journal = frappe.new_doc("Journal Entry")
	journal.update({"voucher_type": "Journal Entry", "company": doc.company, "posting_date": day, "cg_clearing": doc.name, "user_remark": remark})
	for field in (cg_clearing.BRANCH_FIELD, "branch"):
		if doc.branch and journal.meta.has_field(field):
			journal.set(field, doc.branch)
	shared = {"cost_center": doc.cost_center, "user_remark": remark}
	total = flt(flt(doc.clearing_amount) + sum(flt(row.amount) for row in payment.deductions), 2)
	journal.append(
		"accounts",
		{"account": payment.paid_from, "party_type": "Customer", "party": payment.party, "debit_in_account_currency": total, "reference_type": "Payment Entry", "reference_name": payment.name, **shared},
	)
	journal.append("accounts", {"account": payment.paid_to, "credit_in_account_currency": doc.clearing_amount, **shared})
	for row in payment.deductions:
		journal.append("accounts", {"account": row.account, "credit_in_account_currency": row.amount, **shared, "cost_center": row.cost_center or doc.cost_center})
	journal.flags.ignore_permissions = True
	journal.insert()
	journal.submit()
	return journal


# ---- open too long: told on the bell


def remind():
	"""Daily: each register open longer than CG Settings allows, its Assigned To (else the settings' Default Responsible) told, again every 7
	days until it is cleared. On the bell only, no mail."""
	for conf in frappe.get_all("CG Settings", {"enabled": 1, "aging_alert_days": [">", 0]}, ["company", "aging_alert_days", "default_responsible"]):
		late = frappe.get_all(
			cg.REGISTER,
			{"company": conf.company, "docstatus": 1, "status": ["in", cg_clearing.OPEN], "transaction_date": ["<", add_days(today(), -conf.aging_alert_days)]},
			["name", "assigned_to", "reminded_on", "outstanding_amount", "transaction_date", "sender_name", "company"],
		)
		for row in late:
			user = row.assigned_to or conf.default_responsible
			if not user or (row.reminded_on and date_diff(today(), row.reminded_on) < REMIND_EVERY) or not frappe.db.get_value("User", user, "enabled"):
				continue
			amount = frappe.utils.fmt_money(row.outstanding_amount, 0, accrual.company_currency(row.company))
			frappe.get_doc(
				{
					"doctype": "Notification Log",
					"type": "Alert",
					"for_user": user,
					"from_user": "Administrator",
					"document_type": cg.REGISTER,
					"document_name": row.name,
					"subject": _("{0} ({1}) sudah {2} hari belum ketahuan pemiliknya").format(row.name, amount, date_diff(today(), row.transaction_date)),
				}
			).insert(ignore_permissions=True)
			frappe.db.set_value(cg.REGISTER, row.name, "reminded_on", today(), update_modified=False)
			cg.log(row, "Reminder", 0, frappe.utils.get_fullname(user))


# ---- a balance booked before: registered from its journal


def journal_line(journal_entry, row, company, account, register=None):
	"""A posted journal's line on the CG account, and what of it is on no register: {.., available}, or why not."""
	journal = frappe.db.get_value("Journal Entry", journal_entry, ["name", "docstatus", "company", "posting_date", "cheque_date", "cheque_no", "user_remark", "remark", "reversal_of", "cg_register", "cg_clearing"], as_dict=True)
	if not journal or journal.docstatus != 1 or journal.company != company:
		frappe.throw(_("Journal Entry {0} is not a submitted journal of {1}.").format(frappe.bold(journal_entry), frappe.bold(company)))
	if journal.cg_register or journal.cg_clearing:
		frappe.throw(_("Journal Entry {0} is Customer Guarantee's own.").format(frappe.bold(journal_entry)))
	if journal.reversal_of or frappe.db.get_value("Journal Entry", {"reversal_of": journal.name, "docstatus": 1}):
		frappe.throw(_("Journal Entry {0} is reversed.").format(frappe.bold(journal_entry)))
	rows = frappe.get_all(
		"Journal Entry Account", {"parent": journal_entry, "account": account, "credit": [">", 0], **({"name": row} if row else {})}, ["name", "idx", "credit", "cost_center", "user_remark"], order_by="idx"
	)
	lines = []
	for line in rows:
		used = frappe.get_all(cg.REGISTER, {"journal_row": line.name, "docstatus": 1, "status": ["!=", "Reversed"], "name": ["!=", register or ""]}, pluck="original_amount")
		line.available = flt(line.credit - sum(map(flt, used)), 2)
		if line.available > 0:
			lines.append(frappe._dict({**journal, **line, "row": line.name, "user_remark": line.user_remark or journal.user_remark or journal.remark}))
	return lines


def fill_existing(doc):
	"""A draft from a journal posted before."""
	of = cg.settings(doc.company)
	if not of.enabled or not of.cg_account:
		frappe.throw(_("Customer Guarantee is off for {0}: turn it on in CG Settings.").format(frappe.bold(doc.company)), title=_("Customer Guarantee"))
	if not doc.journal_entry:
		frappe.throw(_("Choose the Journal Entry it was booked by."), frappe.MandatoryError)
	lines = journal_line(doc.journal_entry, doc.journal_row, doc.company, of.cg_account, doc.name)
	if not lines:
		frappe.throw(_("Journal Entry {0} has nothing left to register on {1}.").format(frappe.bold(doc.journal_entry), frappe.bold(of.cg_account)), title=_("Existing Journal"))
	if len(lines) > 1:
		frappe.throw(_("Journal Entry {0} has several lines on {1}: choose it again, and which line.").format(frappe.bold(doc.journal_entry), frappe.bold(of.cg_account)), title=_("Existing Journal"))
	line = lines[0]
	doc.original_amount = flt(doc.original_amount) or line.available
	if doc.original_amount < 0 or flt(doc.original_amount - line.available, 2) > 0:
		frappe.throw(_("The journal's line has {0} to register at most.").format(frappe.bold(frappe.format_value(line.available, {"fieldtype": "Currency"}))), title=_("Above the Journal"))
	doc.update(
		{
			"journal_row": line.row,
			"bank_transaction": None,
			"cash_account": None,
			"evidence": None,
			"active_key": None,
			"cg_account": of.cg_account,
			"currency": accrual.company_currency(doc.company),
			"posting_date": line.posting_date,
			"transaction_date": doc.transaction_date or line.cheque_date or line.posting_date,
			"outstanding_amount": doc.original_amount,
			"bank_reference": cstr(doc.bank_reference or line.cheque_no)[:140] or None,
			"bank_description": doc.bank_description or line.user_remark,
			"cost_center": doc.cost_center or line.cost_center,
			**bank_chosen(doc),
		}
	)


def bank_chosen(doc):
	"""The bank of an existing journal's money: the one chosen, else the journal's own."""
	if not doc.bank_account:
		return bank_of(doc.journal_entry)
	row = frappe.db.get_value("Bank Account", doc.bank_account, ["company", "account"], as_dict=True)
	if row.company != doc.company:
		frappe.throw(_("Bank Account {0} is not one of {1}.").format(frappe.bold(doc.bank_account), frappe.bold(doc.company)))
	return {"bank_account": doc.bank_account, "bank_ledger": row.account}


def bank_of(journal_entry):
	"""The bank a journal's money came in on: its first line on a company Bank Account's ledger."""
	ledgers = {row.account: row.name for row in frappe.get_all("Bank Account", {"is_company_account": 1, "account": ["is", "set"]}, ["name", "account"], order_by="is_default")}
	for account in frappe.get_all("Journal Entry Account", {"parent": journal_entry, "debit": [">", 0]}, pluck="account", order_by="idx"):
		if account in ledgers:
			return {"bank_ledger": account, "bank_account": ledgers[account]}
	return {"bank_ledger": None, "bank_account": None}


def lock_existing(doc):
	"""Its journal line held, and what is left of it checked as last committed."""
	credit = flt(frappe.db.get_value("Journal Entry Account", doc.journal_row, "credit", for_update=True))
	used = frappe.db.sql(
		"select sum(original_amount) from `tabCG Register` where journal_row = %s and docstatus = 1 and status != 'Reversed' and name != %s lock in share mode", (doc.journal_row, doc.name)
	)[0][0]
	if flt(flt(doc.original_amount) + flt(used) - credit, 2) > 0:
		frappe.throw(_("Journal Entry {0} changed meanwhile: open this again.").format(frappe.bold(doc.journal_entry)), title=_("Existing Journal"))


# ---- the form


@frappe.whitelist()
def values_for(cg_register: str, clearing_type: str, chosen: str | None = None):
	"""A clearing form's type chosen: its amount, branch, and the transfer this money most likely is."""
	register = frappe.get_doc(cg.REGISTER, cg_register)
	register.check_permission("read")
	values = {"clearing_amount": cg_clearing.available_of(register.name), "branch": register.branch, "cost_center": register.cost_center if clearing_type == OTHER else None, "existing_transfer": None, "transfer_out": None}
	if clearing_type == TRANSFER:
		found = transfers(register)
		pick = next((row for row in found if row["name"] == chosen), None) or (found[0] if len(found) == 1 else None)
		if pick:
			values["existing_transfer" if pick["doctype"] == "Payment Entry" else "transfer_out"] = pick["name"]
	return values


def transfers(register, days=cg.NEAR):
	"""The company's own transfers of this very amount near its date, matched with nothing: booked ones first."""
	if not register.bank_ledger:
		return []
	near = ["between", [add_days(register.transaction_date, -days), add_days(register.transaction_date, days)]]
	amount = flt(register.original_amount)
	taken = lambda field: frappe.get_all(cg_clearing.CLEARING, {field: ["is", "set"], "docstatus": 1, "status": ["not in", ["Rejected", "Reversed"]]}, pluck=field) or [""]
	found = [
		{"doctype": "Payment Entry", "name": row.name, "what": row.paid_from, "date": row.posting_date, "amount": amount}
		for row in frappe.get_all(
			"Payment Entry",
			{"docstatus": 1, "company": register.company, "payment_type": "Internal Transfer", "paid_to": register.bank_ledger, "received_amount": amount, "clearance_date": ["is", "not set"], "posting_date": near, "name": ["not in", taken("existing_transfer")]},
			["name", "paid_from", "posting_date"],
			order_by="posting_date desc",
		)
	]
	return found + [
		{"doctype": "Bank Transaction", "name": row.name, "what": row.bank_account, "date": row.date, "amount": amount}
		for row in frappe.get_all(
			"Bank Transaction",
			{"docstatus": 1, "company": register.company, "withdrawal": amount, "unallocated_amount": amount, "bank_account": ["!=", register.bank_account or ""], "date": near, "name": ["not in", taken("transfer_out")]},
			["name", "bank_account", "date"],
			order_by="date desc",
		)
	]


@frappe.whitelist()
def journal_lines(journal_entry: str, company: str, register: str | None = None):
	"""A register form's journal chosen: its lines on the CG account with something left to register."""
	frappe.has_permission(cg.REGISTER, "create", throw=True)
	frappe.get_doc("Journal Entry", journal_entry).check_permission("read")
	return [{**line, **bank_of(journal_entry)} for line in journal_line(journal_entry, None, company, cg.settings(company).cg_account, register)]


def query(rows, start, page_len):
	return rows[cint(start) : cint(start) + cint(page_len)]


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def transfer_query(doctype, txt, searchfield, start, page_len, filters):
	return choices("Payment Entry", txt, start, page_len, filters)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def withdrawal_query(doctype, txt, searchfield, start, page_len, filters):
	return choices("Bank Transaction", txt, start, page_len, filters)


def choices(doctype, txt, start, page_len, filters):
	"""The transfers of the register's very amount (a month around it), to choose from."""
	register = frappe.get_doc(cg.REGISTER, filters.get("cg_register"))
	register.check_permission("read")
	frappe.has_permission(doctype, "read", throw=True)
	rows = [(row["name"], cg.told(row["date"], row["amount"], row["what"])) for row in transfers(register, 31) if row["doctype"] == doctype and txt.lower() in f"{row['name']} {row['what']}".lower()]
	return query(rows, start, page_len)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def target_query(doctype, txt, searchfield, start, page_len, filters):
	frappe.has_permission(cg_clearing.CLEARING, "read", throw=True)
	return query([(name,) for name in allowed_accounts(filters.get("company")) if txt.lower() in name.lower()], start, page_len)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def journal_query(doctype, txt, searchfield, start, page_len, filters):
	"""The posted journals with a line on the CG account that Customer Guarantee did not make."""
	frappe.has_permission("Journal Entry", "read", throw=True)
	company = filters.get("company")
	rows = frappe.db.sql(
		"""select je.name, je.posting_date, sum(line.credit - (select ifnull(sum(reg.original_amount), 0) from `tabCG Register` reg where reg.journal_row = line.name and reg.docstatus = 1 and reg.status != 'Reversed')),
			je.cheque_no, je.user_remark
		from `tabJournal Entry` je join `tabJournal Entry Account` line on line.parent = je.name
		where je.docstatus = 1 and je.company = %(company)s and line.account = %(account)s and line.credit > 0
			and ifnull(je.cg_register, '') = '' and ifnull(je.cg_clearing, '') = '' and ifnull(je.reversal_of, '') = ''
			and (je.name like %(txt)s or je.user_remark like %(txt)s)
			and line.credit > (select ifnull(sum(reg.original_amount), 0) from `tabCG Register` reg where reg.journal_row = line.name and reg.docstatus = 1 and reg.status != 'Reversed')
		group by je.name order by je.posting_date desc, je.name desc limit %(start)s, %(page_len)s""",
		{"company": company, "account": cg.settings(company).cg_account or "", "txt": f"%{txt}%", "start": cint(start), "page_len": cint(page_len)},
	)
	return [(name, cg.told(day, left, *rest)) for name, day, left, *rest in rows]
