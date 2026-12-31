# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

from imogi_finance.approval import APPROVER_ROLE, LEVELS


EXPENSE = "Expense Request"
PURCHASE = "Purchase (RFQ/PO)"
PAYMENT = "Payment Voucher"
BUDGET = "Budget"
TRANSFER = "Transfer Application"
RELEASE = "Accrual Release Request"
CG = "CG Clearing"


class ApprovalSetting(Document):
	"""Who approves the documents of a Cost Center, a group of them (a branch, the head office) or the whole
	company (its root): the documents of the cost centers under it without a nearer setting of their own (see
	approval.get_setting). One line per rule: an Expense Request goes to the line of its expense accounts (or
	the one for all the other accounts), a purchase (Request for Quotation, else its Purchase Order) to the
	purchase line; up to three approvers, each for the amounts in his range."""

	def before_naming(self):
		# named after its cost center: the company's root for a national one; one setting each
		self.set_level_cost_center()
		if frappe.db.exists("Approval Setting", self.cost_center):
			frappe.throw(
				_("{0} has an Approval Setting already: open it to change its rules.").format(
					_("The company") if self.level == "National" else frappe.bold(self.cost_center)
				),
				frappe.DuplicateEntryError,
				title=_("Setting Exists"),
			)

	def validate(self):
		self.set_level_cost_center()
		seen = set()
		catch_all = {EXPENSE: 0, PAYMENT: 0}
		single = {PURCHASE: 0, BUDGET: 0, TRANSFER: 0, RELEASE: 0, CG: 0}
		for row in self.approval_lines:
			row.applies_to = row.applies_to or EXPENSE
			if row.applies_to in single:
				# one rule for every purchase / budget request / transfer application / accrual release: no account
				row.expense_account = None
				row.all_accounts = 0
				single[row.applies_to] += 1
			elif row.all_accounts:
				row.expense_account = None
				catch_all[row.applies_to] += 1
			elif not row.expense_account:
				frappe.throw(_("Row {0}: choose the account, or tick All Other Accounts.").format(row.idx))
			elif (row.applies_to, row.expense_account) in seen:
				frappe.throw(_("Row {0}: account {1} has a {2} line already.").format(row.idx, frappe.bold(row.expense_account), _(row.applies_to)))
			else:
				seen.add((row.applies_to, row.expense_account))
			self.validate_levels(row)
		for applies_to, count in catch_all.items():
			if count > 1:
				frappe.throw(_("Only one {0} line can be for All Other Accounts.").format(_(applies_to)))
		for applies_to, count in single.items():
			if count > 1:
				frappe.throw(_("Only one line can be for {0}.").format(_(applies_to)))
		self.set_summary()

	def set_level_cost_center(self):
		"""The cost center of the level: National, the company's root (the whole company); Branch, a group (a
		branch, the head office); Cost Center, one that is not a group."""
		self.level = self.level or "Cost Center"
		if self.level == "National":
			if user_cost_center_group():
				frappe.throw(_("Only a manager sets the national approvals."))
			self.company = self.company or frappe.defaults.get_user_default("Company") or frappe.db.get_single_value("Global Defaults", "default_company")
			self.cost_center = national_cost_center(self.company)
			if not self.cost_center:
				frappe.throw(_("Company {0} has no root cost center.").format(frappe.bold(self.company)))
			return
		if not self.cost_center:
			frappe.throw(_("Choose the {0}.").format(_("branch") if self.level == "Branch" else _("cost center")))
		center = frappe.db.get_value("Cost Center", self.cost_center, ["is_group", "parent_cost_center"], as_dict=True)
		if self.level == "Branch" and not (center.is_group and center.parent_cost_center):
			frappe.throw(_("Choose a branch (a group of cost centers), or set the Level to National / Cost Center."))
		if self.level == "Cost Center" and center.is_group:
			frappe.throw(_("{0} is a group: set the Level to Branch.").format(frappe.bold(self.cost_center)))

	def set_summary(self):
		"""What the list shows: the branch (the group, a cost center's group), the scope, the rules (how many expense accounts, whether
		one line is for all the others, and purchases) and the approvers of each level."""
		center = frappe.db.get_value("Cost Center", self.cost_center, ["is_group", "parent_cost_center", "lft", "rgt"], as_dict=True)
		# the branch: the group itself, a cost center's group
		self.cost_center_group = self.cost_center if center.is_group else center.parent_cost_center
		self.scope = scope_of(self.cost_center, center)
		# the list in the cost center tree's order, each indented by its depth (the national one first)
		self.tree_order = center.lft
		self.tree_depth = frappe.db.count("Cost Center", {"lft": ["<", center.lft], "rgt": [">", center.rgt]})
		expense = [row for row in self.approval_lines if row.applies_to == EXPENSE]
		accounts = sum(1 for row in expense if not row.all_accounts)
		self.has_expense_rules = int(bool(expense))
		self.has_all_accounts = int(any(row.all_accounts for row in expense))
		parts = [_("{0} account").format(accounts) if accounts == 1 else _("{0} accounts").format(accounts)] if accounts else []
		if self.has_all_accounts:
			parts.append(_("all other accounts"))
		rules = [" + ".join(parts)] if parts else []
		if any(row.applies_to == PAYMENT for row in self.approval_lines):
			rules.append(_("payment vouchers"))
		if any(row.applies_to == PURCHASE for row in self.approval_lines):
			rules.append(_("purchases"))
		if any(row.applies_to == BUDGET for row in self.approval_lines):
			rules.append(_("budget requests"))
		if any(row.applies_to == TRANSFER for row in self.approval_lines):
			rules.append(_("transfer applications"))
		if any(row.applies_to == RELEASE for row in self.approval_lines):
			rules.append(_("accrual releases"))
		if any(row.applies_to == CG for row in self.approval_lines):
			rules.append(_("CG clearings"))
		self.rules_summary = " · ".join(rules)
		levels = []
		for level in LEVELS:
			users = list(dict.fromkeys(row.get(f"level_{level}_user") for row in self.approval_lines if row.get(f"level_{level}_user")))
			# each level's column in the list: the first approver, and how many more (the table says them all)
			summary = f"{frappe.utils.get_fullname(users[0])}{f' +{len(users) - 1}' if len(users) > 1 else ''}" if users else None
			self.set(f"level_{level}_summary", summary)
			if summary:
				levels.append(f"L{level}: {summary}")
		self.approvers_summary = " · ".join(levels)[:140]

	def validate_levels(self, row):
		if not any(row.get(f"level_{level}_user") for level in LEVELS):
			frappe.throw(_("Row {0}: set at least one approver.").format(row.idx))
		for level in LEVELS:
			user = row.get(f"level_{level}_user")
			if not user:
				row.set(f"level_{level}_min_amount", 0)
				row.set(f"level_{level}_max_amount", 0)
				continue
			low, high = flt(row.get(f"level_{level}_min_amount")), flt(row.get(f"level_{level}_max_amount"))
			if high and high < low:
				frappe.throw(_("Row {0}, level {1}: the maximum is below the minimum.").format(row.idx, level))
			# the approver opens the documents to approve them
			if row.applies_to == PURCHASE:
				missing = [_(dt) for dt in ("Request for Quotation", "Purchase Order") if not frappe.has_permission(dt, "read", user=user)]
				if missing:
					frappe.msgprint(
						_("Row {0}, level {1}: {2} cannot open {3}, so cannot approve them. Give a role that can (Purchase Manager).").format(
							row.idx, level, frappe.bold(user), " / ".join(missing)
						),
						indicator="orange",
						alert=True,
					)
			elif APPROVER_ROLE not in frappe.get_roles(user):
				frappe.msgprint(
					_("Row {0}, level {1}: {2} has no {3} role, so cannot open the requests to approve.").format(
						row.idx, level, frappe.bold(user), frappe.bold(APPROVER_ROLE)
					),
					indicator="orange",
					alert=True,
				)


def national_cost_center(company):
	"""The company's root cost center: a national setting's."""
	return frappe.db.get_value("Cost Center", {"company": company, "is_group": 1, "parent_cost_center": ["in", ["", None]]}, "name") if company else None


def scope_of(cost_center, center=None):
	"""What a setting covers: the whole company (the root), a group's cost centers, or one cost center."""
	center = center or frappe.db.get_value("Cost Center", cost_center, ["is_group", "parent_cost_center", "lft", "rgt"], as_dict=True)
	if not center.is_group:
		return _("Cost center")
	count = frappe.db.count("Cost Center", {"lft": [">", center.lft], "rgt": ["<", center.rgt], "is_group": 0})
	label = _("National") if not center.parent_cost_center else _("Branch")
	return _("{0} · {1} cost centers").format(label, count)


@frappe.whitelist()
def get_coverage(name: str) -> list:
	"""The cost centers under a setting (not groups), each with the setting its Expense Requests, its Payment
	Vouchers and its purchases go by (approval.get_setting): this one, a nearer one of their own, or none."""
	from imogi_finance import approval

	frappe.has_permission(approval.SETTING, "read", name, throw=True)
	cost_center = frappe.db.get_value(approval.SETTING, name, "cost_center")
	lft, rgt = frappe.db.get_value("Cost Center", cost_center, ["lft", "rgt"])
	centers = frappe.get_all(
		"Cost Center", filters={"lft": [">=", lft], "rgt": ["<=", rgt], "is_group": 0}, fields=["name", "parent_cost_center"], order_by="lft"
	)
	by_type = {applies_to: approval.settings_with_rules(applies_to) for applies_to in (approval.EXPENSE, approval.PAYMENT, approval.PURCHASE, approval.BUDGET, approval.TRANSFER, approval.RELEASE, approval.CG)}
	out = []
	for center in centers:
		chain = approval.ancestors(center.name)
		out.append(
			{
				"cost_center": center.name,
				"group": center.parent_cost_center,
				"expense": approval.resolve(chain, by_type[approval.EXPENSE]),
				"payment": approval.resolve(chain, by_type[approval.PAYMENT]),
				"purchase": approval.resolve(chain, by_type[approval.PURCHASE]),
				"budget": approval.resolve(chain, by_type[approval.BUDGET]),
				"transfer": approval.resolve(chain, by_type[approval.TRANSFER]),
				"release": approval.resolve(chain, by_type[approval.RELEASE]),
				"cg": approval.resolve(chain, by_type[approval.CG]),
			}
		)
	return out


# roles that set up approvals for any cost center
ALL_COST_CENTERS_ROLES = ("System Manager", "Accounts Manager")


def user_cost_center_group(user=None):
	"""The cost center group of the user's branch (their active Employee's Branch, its Cost Center, that one's
	parent): the cost centers of their branch. None: all of them (a manager, or a user without a branch)."""
	user = user or frappe.session.user
	if user == "Administrator" or set(ALL_COST_CENTERS_ROLES) & set(frappe.get_roles(user)):
		return None
	branch = frappe.db.get_value("Employee", {"user_id": user, "status": "Active"}, "branch")
	if not branch or not frappe.get_meta("Branch").has_field("cost_center"):
		return None
	cost_center = frappe.db.get_value("Branch", branch, "cost_center")
	return cost_center and frappe.db.get_value("Cost Center", cost_center, "parent_cost_center")


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def cost_center_query(doctype, txt, searchfield, start, page_len, filters):
	"""Cost Center of an Approval Setting: the user's branch's (see user_cost_center_group; its group too), all
	for a manager (groups and the company's root too), of the company; the name only (one line each), in tree
	order."""
	filters = frappe._dict(filters or {})
	# groups too: a setting for a branch / the head office / the company covers the cost centers under it
	conditions = {"disabled": 0}
	if filters.company:
		conditions["company"] = filters.company
	# by the setting's level: a branch (a group, not the root) or a cost center (not a group)
	if filters.level == "Branch":
		conditions["is_group"] = 1
		conditions["parent_cost_center"] = ("is", "set")
	elif filters.level == "Cost Center":
		conditions["is_group"] = 0
	group = user_cost_center_group()
	if group:
		lft, rgt = frappe.db.get_value("Cost Center", group, ["lft", "rgt"])
		conditions["lft"] = (">=", lft)
		conditions["rgt"] = ("<=", rgt)
	return frappe.get_list(
		"Cost Center",
		filters=conditions,
		or_filters={"name": ("like", f"%{txt}%"), "cost_center_name": ("like", f"%{txt}%")} if txt else None,
		fields=["name"],
		order_by="lft",
		start=start,
		# all of them (a company has some tens): Frappe's 10 left the head office's departments, last in the
		# tree, out of the dropdown until typed
		page_length=max(cint(page_len), 500),
		as_list=True,
	)
