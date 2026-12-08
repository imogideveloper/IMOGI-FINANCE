"""Approval routes: expense requests, and purchase requests / orders (purchase_approval.py).

An Approval Setting holds the rules of one Cost Center, a group (a branch, the head office) or the company's
root: Expense Request lines for given expense accounts (or one line for all the others) and one line for
purchases, each with up to three approvers, every approver taking the amounts in his range. A document takes
the setting nearest to its cost center, going up the tree (its own, else its group's, ... else the company's),
that has rules for it (Expense Request / purchase): those rules only, not merged with the ones above. A request
gets the approvers of that setting's line for its accounts whose range holds its amount, and goes through them
level by level; a purchase, those of the purchase line.

The Expense Request keeps the approval in its status; a Request for Quotation / Purchase Order, whose status
is ERPNext's, in approval_status.
"""

import frappe
from frappe import _
from frappe.desk.form.assign_to import _add as assign_to, set_status
from frappe.utils import flt, now_datetime

LEVELS = (1, 2, 3)
APPROVER_ROLE = "Expense Approver"


SETTING = "Approval Setting"
EXPENSE = "Expense Request"
PURCHASE = "Purchase (RFQ/PO)"
PAYMENT = "Payment Voucher"
# an Additional Budget / Budget Reclass Request (budget_control.py)
BUDGET = "Budget"
# a Transfer Application (transfer_application.py): one line, every application, by its amount
TRANSFER = "Transfer Application"
# a Bank Entry journal (bank_entry_approval.py): one line, every journal, by its total - and the only kind
# approved on the draft, since it is the submit that posts it
BANK = "Bank Entry"
# the kinds of rule by account (each account's line, else the one for all the others); a purchase's and a
# budget request's are one line each
ACCOUNT_RULES = (EXPENSE, PAYMENT)
SINGLE_LINE = (PURCHASE, BUDGET, TRANSFER, BANK)


def get_setting(cost_center, applies_to=EXPENSE):
	"""The active Approval Setting a document of a cost center goes by, for an Expense Request or a purchase: the
	nearest up the cost center tree (the cost center's own, else its parent's, ... else the root's) with rules
	for it; None without one."""
	if not cost_center:
		return None
	return resolve(ancestors(cost_center), settings_with_rules(applies_to))


def ancestors(cost_center):
	"""The cost center and the groups above it, nearest first."""
	lft, rgt = frappe.db.get_value("Cost Center", cost_center, ["lft", "rgt"]) or (None, None)
	if lft is None:
		return [cost_center]
	return frappe.get_all("Cost Center", filters={"lft": ["<=", lft], "rgt": [">=", rgt]}, order_by="lft desc", pluck="name")


def common_cost_center(cost_centers):
	"""The nearest cost center all the given ones are under (itself when one): a document's lines' cost centers
	-> the one its approvers are found from (a branch for lines of two divisions of it, the company's root for
	lines of two branches)."""
	names = list(dict.fromkeys(filter(None, cost_centers)))
	if not names:
		return None
	chains = [ancestors(name) for name in names]
	shared = set(chains[0]).intersection(*chains[1:])
	return next((cost_center for cost_center in chains[0] if cost_center in shared), None)


def settings_with_rules(applies_to):
	"""{cost center: setting} of the active settings with rules for an Expense Request / a purchase."""
	names = frappe.get_all(SETTING, filters={"is_active": 1}, pluck="name")
	with_rules = set(frappe.get_all("Approval Line", filters={"parenttype": SETTING, "parent": ["in", names or [""]], "applies_to": applies_to}, pluck="parent"))
	return {row.cost_center: row.name for row in frappe.get_all(SETTING, filters={"name": ["in", list(with_rules) or [""]]}, fields=["name", "cost_center"])}


def resolve(chain, by_cost_center):
	"""The setting of the nearest cost center of a chain (nearest first) that has one."""
	return next((by_cost_center[cost_center] for cost_center in chain if cost_center in by_cost_center), None)


def lines_of(setting, applies_to):
	return frappe.get_all(
		"Approval Line",
		filters={"parent": setting, "parenttype": SETTING, "applies_to": applies_to},
		fields=["*"],
		order_by="idx",
	)


def route_for(setting, accounts, amount, applies_to=EXPENSE):
	"""{level: approver} of a setting for the accounts and the amount: the line of each account (or the
	setting's line for all accounts) of the kind of document, each level whose range holds the amount. Every
	account must lead to the same approvers."""
	lines = lines_of(setting, applies_to)
	by_account = {line.expense_account: line for line in lines if line.expense_account and not line.all_accounts}
	fallback = next((line for line in lines if line.all_accounts), None)

	route = None
	for account in dict.fromkeys(accounts):
		line = by_account.get(account) or fallback
		if not line:
			frappe.throw(
				_("Approval Setting {0} has no {1} rule for account {2}, nor one for all accounts.").format(
					frappe.bold(setting), _(applies_to), frappe.bold(account)
				),
				title=_("No Approval Rule"),
			)
		levels = levels_for(line, amount)
		if route is not None and levels != route:
			frappe.throw(
				_("The accounts of this document have different approvers. Split it into one document per approval rule."),
				title=_("Different Approvers"),
			)
		route = levels
	return route or {}


def levels_for(line, amount):
	"""The approvers of a line whose range (minimum to maximum, no maximum: no upper limit) holds the amount."""
	route = {}
	for level in LEVELS:
		user = line.get(f"level_{level}_user")
		if not user:
			continue
		low, high = flt(line.get(f"level_{level}_min_amount")), flt(line.get(f"level_{level}_max_amount"))
		if amount >= low and (not high or amount <= high):
			route[level] = user
	return route


# documents whose own status says the approval (the others, ERPNext's status theirs: approval_status)
OWN_STATUS = ("Expense Request", "Administrative Payment Voucher", "Additional Budget Request", "Budget Reclass Request", "Transfer Application")

# approved while still a draft, their submit being what the approval gates (bank_entry_approval.py); every
# other kind is approved after it is submitted
DRAFT_APPROVAL = ("Journal Entry",)


def status_field(doc):
	return "status" if doc.doctype in OWN_STATUS else "approval_status"


def start(doc, accounts, amount, applies_to=EXPENSE):
	"""On submit: the route of the document's cost center for its kind (Expense Request / Payment Voucher), its
	approvers on the document, and the first one asked (a ToDo). Amounts no approver's range holds need no
	approval."""
	setting = get_setting(doc.cost_center, applies_to)
	if not setting:
		frappe.throw(
			_("No active Approval Setting with {0} rules for Cost Center {1} or a group above it (up to the company). Ask your accounts manager to set up its approvers.").format(
				_(applies_to), frappe.bold(doc.cost_center)
			),
			title=_("No Approval Setting"),
		)
	begin(doc, setting, route_for(setting, accounts, amount, applies_to))


def start_single(doc, applies_to, amount, cost_center=None, ask_now=True):
	"""On submit, a kind with one line (a budget request): the route of that line of the nearest setting with
	one, for the amount."""
	cost_center = cost_center or doc.cost_center
	setting = get_setting(cost_center, applies_to)
	line = setting and next(iter(lines_of(setting, applies_to)), None)
	if not line:
		frappe.throw(
			_("No active Approval Setting with a {0} line for Cost Center {1} or a group above it (up to the company). Ask your accounts manager to set up its approvers.").format(
				_(applies_to), frappe.bold(cost_center or _("(none)"))
			),
			title=_("No Approval Setting"),
		)
	begin(doc, setting, levels_for(line, flt(amount)), ask_now=ask_now)


def begin(doc, setting, route, ask_now=True):
	"""A route ({level: approver}) on the document, and its first approver asked; none: Approved at once.

	ask_now=False sets the route without asking anyone yet, for a caller that runs before its document has
	been written (a draft's validate): it asks once the save has gone through, so a save that then fails
	assigns nobody and mails nobody."""
	doc.approval_setting = setting
	for level in LEVELS:
		doc.set(f"level_{level}_user", route.get(level))
		doc.set(f"level_{level}_approved_on", None)
	doc.rejected_by = doc.rejected_on = doc.rejection_reason = None
	first = min(route) if route else 0
	doc.current_level = first
	doc.set(status_field(doc), "Pending Approval" if first else "Approved")
	if first and ask_now:
		ask(doc, first)


def approve(doc):
	"""The current approver approves: on to the next level, or Approved after the last one."""
	level = check_approver(doc)
	doc.db_set(f"level_{level}_approved_on", now_datetime(), update_modified=False)
	done(doc, level)
	following = [later for later in LEVELS if later > level and doc.get(f"level_{later}_user")]
	if following:
		doc.db_set("current_level", following[0])
		ask(doc, following[0])
	else:
		doc.db_set({"current_level": 0, status_field(doc): "Approved"})
		# for the apps' doc_events (e.g. the date it was approved)
		doc.run_method("on_approved")
		# and back to whoever asked for it, who has heard nothing since they submitted it
		from imogi_finance.approval_email import notify_requester

		notify_requester(doc)
	doc.add_comment("Info", _("Approved (level {0})").format(level))
	doc.notify_update()


def reject(doc, reason):
	"""The current approver rejects, with the reason. The requester cancels and amends it to ask again."""
	if not (reason or "").strip():
		frappe.throw(_("Give the reason of the rejection."))
	level = check_approver(doc)
	done(doc, level)
	doc.db_set(
		{
			status_field(doc): "Rejected",
			"current_level": 0,
			"rejected_by": frappe.session.user,
			"rejected_on": now_datetime(),
			"rejection_reason": reason.strip(),
		}
	)
	doc.add_comment("Info", _("Rejected (level {0}): {1}").format(level, reason.strip()))
	# and back to whoever asked for it, with the reason: this is the outcome they have to act on
	from imogi_finance.approval_email import notify_rejection

	notify_rejection(doc)
	doc.notify_update()


def check_approver(doc):
	# a draft for the kinds approved before they are submitted (DRAFT_APPROVAL), submitted for the rest
	wanted = 0 if doc.doctype in DRAFT_APPROVAL else 1
	if doc.docstatus != wanted or doc.get(status_field(doc)) != "Pending Approval":
		frappe.throw(_("{0} is not waiting for approval.").format(doc.name))
	level = doc.current_level
	approver = doc.get(f"level_{level}_user")
	if frappe.session.user != approver:
		frappe.throw(
			_("Level {0} of {1} is approved by {2}.").format(level, doc.name, frappe.bold(approver)),
			frappe.PermissionError,
			title=_("Not Your Approval"),
		)
	return level


def ask(doc, level):
	user = doc.get(f"level_{level}_user")
	assign_to(
		{
			"assign_to": [user],
			"doctype": doc.doctype,
			"name": doc.name,
			"description": _("Approve {0} {1} (level {2})").format(_(doc.doctype), doc.name, level),
			"notify": 1,
		},
		ignore_permissions=True,
	)
	# the assignment above sends Frappe's own one-line mail; this is the one that carries the
	# amount, who asked, and a link - worded in IMOGI Approval Notification. It cannot raise.
	from imogi_finance.approval_email import notify_approver

	notify_approver(doc, level, user)


def done(doc, level):
	user = doc.get(f"level_{level}_user")
	if user and frappe.db.exists("ToDo", {"reference_type": doc.doctype, "reference_name": doc.name, "allocated_to": user, "status": "Open"}):
		set_status(doc.doctype, doc.name, assign_to=user, status="Closed", ignore_permissions=True)


def close_all(doc):
	"""Cancelled: no approval is asked anymore."""
	for level in LEVELS:
		user = doc.get(f"level_{level}_user")
		if user:
			done(doc, level)


@frappe.whitelist()
def get_steps(doctype: str, name: str) -> list:
	"""A document's approval, level by level (for its Approval tab): who, and approved (when), waiting (since when
	it was asked of them), rejected (by whom, when, why) or not yet."""
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("read")
	if doctype == "Internal Charge":
		return charge_steps(doc)
	status = doc.get(status_field(doc))
	steps = []
	for level in LEVELS:
		user = doc.get(f"level_{level}_user")
		if not user:
			continue
		step = {"level": level, "user": user, "name": frappe.utils.get_fullname(user), "approved_on": doc.get(f"level_{level}_approved_on")}
		if step["approved_on"]:
			step["state"] = "approved"
		elif status == "Rejected" and doc.get("rejected_by") == user:
			step.update({"state": "rejected", "on": doc.get("rejected_on"), "reason": doc.get("rejection_reason")})
		elif status == "Pending Approval" and doc.current_level == level:
			asked = frappe.db.get_value(
				"ToDo", {"reference_type": doctype, "reference_name": name, "allocated_to": user, "status": "Open"}, "creation"
			)
			step.update({"state": "waiting", "since": asked or doc.modified})
		else:
			step["state"] = "later" if status == "Pending Approval" else "skipped"
		steps.append(step)
	return steps


def charge_steps(doc):
	"""An Internal Charge's approval: each line's approvers (of the cost center it charges), level by level."""
	import json

	steps = []
	for row in doc.lines:
		route = {int(level): user for level, user in json.loads(row.route or "{}").items()}
		place = row.target_cost_center.rsplit(" - ", 1)[0]
		for level in sorted(route):
			user = route[level]
			step = {"level": level, "label": _("{0} · Level {1}").format(place, level), "user": user, "name": frappe.utils.get_fullname(user)}
			if row.line_status == "Approved" or (row.line_status == "Pending" and level < row.current_level):
				step.update({"state": "approved", "approved_on": row.approved_on if level == max(route) else None})
			elif row.line_status == "Rejected" and level == row.current_level:
				step.update({"state": "rejected", "on": doc.rejected_on, "reason": doc.rejection_reason})
			elif row.line_status == "Pending" and level == row.current_level and doc.status == "Pending Approval":
				asked = frappe.db.get_value("ToDo", {"reference_type": doc.doctype, "reference_name": doc.name, "allocated_to": user, "status": "Open"}, "creation")
				step.update({"state": "waiting", "since": asked or doc.modified})
			else:
				step["state"] = "later" if doc.status == "Pending Approval" else "skipped"
			steps.append(step)
	return steps
