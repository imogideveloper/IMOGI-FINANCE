"""Approval of a Bank Entry: the Journal Entry that Make Bank Entry creates (a Payroll Entry's payment), and
any other journal posted with voucher_type "Bank Entry".

Unlike every other approval in this app, which runs when a document is submitted, this one runs on the
draft. A Journal Entry's submit is what posts the General Ledger, so there would be nothing left to approve
afterwards: here the approvers are asked as soon as the draft is saved, and the submit itself is what waits
for them - check() refuses it until Approved.

The route is approval.py's, like a Transfer Application's: the Bank Entry line of the Approval Setting
nearest the journal's cost center, for the journal's total. Raising that total (or moving it to another cost
center) after it was approved asks the approvers again, so nothing is ever submitted for an amount nobody
approved.
"""

import frappe
from frappe import _
from frappe.utils import flt

from imogi_finance import approval

DOCTYPE = "Journal Entry"
VOUCHER_TYPE = "Bank Entry"
PAYROLL = "Payroll Entry"
PENDING = "Pending Approval"


def applies(doc):
	"""Only the journal that pays a payroll run.

	The voucher type alone is not the test. The Bank Reconciliation Tool posts its own journals as
	"Bank Entry" as well, and those are an accountant squaring a statement line against an account --
	part of reconciling, not a payment anybody needs to approve. On this site they outnumber the payroll
	ones better than ten to one, so going by voucher type alone put the approval in front of almost
	exactly the wrong set of journals.

	What marks a payroll payment is the Payroll Entry its lines point back at. That is how hrms itself
	recognises them too (payroll_entry.py: voucher_type in Bank / Cash Entry, and a line whose
	reference_type is "Payroll Entry")."""
	if doc.doctype != DOCTYPE or doc.get("voucher_type") != VOUCHER_TYPE:
		return False
	return any(
		row.get("reference_type") == PAYROLL and row.get("reference_name")
		for row in doc.get("accounts") or []
	)


def cost_center_of(doc):
	"""The cost center the journal is approved by: the nearest group all its lines' cost centers are under
	(the company's root for lines of two branches), else the company's default."""
	centers = [row.get("cost_center") for row in doc.get("accounts") or [] if row.get("cost_center")]
	company = doc.get("company")
	return (
		approval.common_cost_center(centers)
		or frappe.db.get_value("Company", company, "cost_center")
		# no default on the Company (it is blank on this site): the company's own root
		or frappe.db.get_value("Cost Center", {"company": company, "is_group": 1, "parent_cost_center": ("in", ("", None))}, "name")
	)


def asked_for(doc):
	"""What the approval was asked for. Either of these changing asks the approvers again."""
	return flt(doc.get("total_debit")), cost_center_of(doc)


def start(doc, method=None):
	"""On save of a draft: its route, its approvers on it, and Pending Approval (no approver whose range
	holds the amount: Approved at once). An approval already asked for this very amount and cost center is
	left as it stands, so saving the draft again does not discard the approvals already given."""
	if not applies(doc) or doc.docstatus != 0:
		return
	before = doc.get_doc_before_save()
	if doc.get("approval_status") and before and asked_for(doc) == asked_for(before):
		return
	cost_center = cost_center_of(doc)
	if not has_rule(cost_center):
		# Nobody is set up to approve a Bank Entry here yet. The journal then behaves exactly as it did
		# before this feature existed -- saved and submitted freely -- rather than being refused for a
		# setting its author cannot be expected to know about. It starts going through approval the
		# moment an Approval Setting at or above its cost center gains a Bank Entry line.
		return
	# ask_now=False: the approver is asked from notify() below instead, once the save this belongs to has
	# actually gone through
	approval.start_single(doc, approval.BANK, flt(doc.total_debit), cost_center, ask_now=False)


def has_rule(cost_center):
	"""Whether anyone is set up to approve a Bank Entry for this cost center (or a group above it)."""
	setting = approval.get_setting(cost_center, approval.BANK)
	return bool(setting and next(iter(approval.lines_of(setting, approval.BANK)), None))


def notify(doc, method=None):
	"""After the draft is saved: the current approver's ToDo and mail. Here and not in start() so that a
	save which then fails assigns nobody and mails nobody."""
	if not applies(doc) or doc.docstatus != 0 or doc.get("approval_status") != PENDING:
		return
	level = int(doc.get("current_level") or 0)
	user = doc.get(f"level_{level}_user") if level else None
	if not user:
		return
	# already asked (this save changed something else, or an earlier level is still waiting)
	if frappe.db.exists(
		"ToDo",
		{"reference_type": doc.doctype, "reference_name": doc.name, "allocated_to": user, "status": "Open"},
	):
		return
	approval.ask(doc, level)


def check(doc, method=None):
	"""Submitted once approved: it is the submit that posts the General Ledger."""
	if not applies(doc):
		return
	status = doc.get("approval_status")
	# Approved, or never asked for because no approvers are set up for it: nothing to hold the submit
	if status not in ("Pending Approval", "Rejected"):
		return
	frappe.throw(
		_("Bank Entry {0} is {1}: it is submitted once its approvers have approved it (see its Approval tab).").format(
			frappe.bold(doc.name), _(status).lower()
		),
		title=_("Not Approved"),
	)


def cancel(doc, method=None):
	if applies(doc):
		approval.close_all(doc)


def document(name):
	doc = frappe.get_doc(DOCTYPE, name)
	if not applies(doc):
		frappe.throw(_("No approval for {0}.").format(name))
	return doc


@frappe.whitelist()
def approve(name: str):
	approval.approve(document(name))


@frappe.whitelist()
def reject(name: str, reason: str):
	approval.reject(document(name), reason)
