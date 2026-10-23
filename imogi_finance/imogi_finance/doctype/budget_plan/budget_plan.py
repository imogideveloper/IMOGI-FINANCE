# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_months, flt, formatdate, get_datetime, get_first_day, get_last_day, getdate

from imogi_finance.imogi_finance.doctype.additional_budget_request.additional_budget_request import validate_account

# its control actions, as the Budget's own fields (the same names): where each applies, its check, its annual and
# monthly action
CONTROLS = [
	("Actual Expenses", "applicable_on_booking_actual_expenses", "action_if_annual_budget_exceeded", "action_if_accumulated_monthly_budget_exceeded"),
	("Purchase Order", "applicable_on_purchase_order", "action_if_annual_budget_exceeded_on_po", "action_if_accumulated_monthly_budget_exceeded_on_po"),
	("Material Request", "applicable_on_material_request", "action_if_annual_budget_exceeded_on_mr", "action_if_accumulated_monthly_budget_exceeded_on_mr"),
	(
		"Cumulative Expense",
		"applicable_on_cumulative_expense",
		"action_if_annual_exceeded_on_cumulative_expense",
		"action_if_accumulated_monthly_exceeded_on_cumulative_expense",
	),
]


class BudgetPlan(Document):
	"""A cost center's budget for a fiscal year in one form, as v15's Budget had it: its expense accounts and their
	annual amounts, one monthly pattern for them all (even, or a percentage per month: v15's Monthly
	Distribution), and its control actions. ERPNext v16 keeps one Budget per account: on submit, each account's
	Budget of the cost center and year is made (or revised, when there is one), with that pattern and those
	actions, and named on its line. Those budgets then change by Additional Budget / Budget Reclass Requests
	(approved), not by hand. Cancelled: the budgets it made cancelled too."""

	def validate(self):
		self.validate_unique()
		seen = set()
		for row in self.accounts:
			validate_account(row.account, self.company)
			if row.account in seen:
				frappe.throw(_("Row {0}: {1} is in the plan already.").format(row.idx, frappe.bold(row.account)))
			seen.add(row.account)
			if flt(row.amount) <= 0:
				frappe.throw(_("Row {0}: the annual amount must be above zero.").format(row.idx))
		if frappe.db.get_value("Cost Center", self.cost_center, "company") != self.company:
			frappe.throw(_("Cost Center {0} is not of {1}.").format(frappe.bold(self.cost_center), frappe.bold(self.company)))
		self.total_amount = sum(flt(row.amount) for row in self.accounts)
		self.set_periods()
		self.validate_controls()

	def validate_controls(self):
		"""Where it applies, both its actions."""
		for label, check, annual, monthly in CONTROLS:
			if self.get(check) and not (self.get(annual) and self.get(monthly)):
				frappe.throw(_("Control Action: {0} needs its Annual and Monthly Action.").format(frappe.bold(_(label))), title=_("Control Action"))

	def controls(self, row):
		"""The Budget's control fields for an account: the plan's, the account's own annual action (when it has
		one) in place of the plan's wherever it applies; where it does not, no action."""
		values = {}
		for _label, check, annual, monthly in CONTROLS:
			on = 1 if self.get(check) else 0
			values[check] = on
			values[annual] = (row.annual_action or self.get(annual)) if on else None
			values[monthly] = self.get(monthly) if on else None
		return values

	def validate_unique(self):
		other = frappe.db.get_value(
			"Budget Plan",
			{"cost_center": self.cost_center, "fiscal_year": self.fiscal_year, "docstatus": ["<", 2], "name": ["!=", self.name]},
			"name",
		)
		if other:
			frappe.throw(
				_("{0} has a Budget Plan for {1} already: {2}.").format(frappe.bold(self.cost_center), self.fiscal_year, frappe.bold(other)),
				title=_("Plan Exists"),
			)

	def set_periods(self):
		"""Custom: a row per month of the fiscal year (kept as typed when the months are the same), their
		percentages adding up to 100."""
		if self.distribution != "Custom":
			self.periods = []
			return
		months = months_of(self.fiscal_year)
		if [(getdate(row.start_date), getdate(row.end_date)) for row in self.periods] != [(start, end) for start, end, _label in months]:
			share = flt(100 / len(months), 3)
			self.periods = []
			for start, end, label in months:
				self.append("periods", {"period": label, "start_date": start, "end_date": end, "percent": share})
		total = sum(flt(row.percent) for row in self.periods)
		if abs(total - 100) > 0.1:
			frappe.throw(_("The months' percentages add up to {0}%, not 100%.").format(flt(total, 3)), title=_("Distribution"))

	def on_submit(self):
		for row in self.accounts:
			row.db_set("budget", self.make_budget(row))

	def make_budget(self, row):
		"""The account's Budget for the cost center and year: a revision of the one there is (ERPNext's way: the
		old one cancelled, the new one submitted), else a new one; with the plan's amount, pattern and actions."""
		from imogi_finance.budget_control import own_budget

		start = frappe.db.get_value("Fiscal Year", self.fiscal_year, "year_start_date")
		current = own_budget(self.company, self.cost_center, row.account, start)
		controls = self.controls(row)
		if current and self.adopts(current.name, row, controls):
			# as the plan has it already (a plan made from the budgets there are): taken as it is, not revised
			frappe.db.set_value("Budget", current.name, "budget_plan", self.name)
			frappe.get_doc("Budget", current.name).add_comment("Info", _("Budget Plan {0}").format(self.name))
			return current.name
		if current:
			old = frappe.get_doc("Budget", current.name)
			old.flags.ignore_permissions = True
			old.flags.ignore_links = True
			old.cancel()
			budget = frappe.copy_doc(old)
			budget.docstatus = 0
			budget.revision_of = old.name
		else:
			budget = frappe.new_doc("Budget")
			budget.update(
				{
					"company": self.company,
					"budget_against": "Cost Center",
					"cost_center": self.cost_center,
					"account": row.account,
					"from_fiscal_year": self.fiscal_year,
					"to_fiscal_year": self.fiscal_year,
					"distribution_frequency": "Monthly",
				}
			)
		budget.budget_plan = self.name
		budget.flags.imf_budget_source = self.doctype
		budget.budget_amount = flt(row.amount)
		budget.distribution_frequency = "Monthly"
		budget.distribute_equally = 0 if self.distribution == "Custom" else 1
		budget.update(controls)
		budget.flags.ignore_permissions = True
		if self.distribution == "Custom":
			if budget.is_new() and not budget.revision_of:
				# a new budget spreads itself evenly when first saved (ERPNext): the plan's months set after
				budget.insert()
			self.set_months(budget)
			budget.save() if not budget.is_new() else budget.insert()
		else:
			# (a revision keeps the old one's months: set evenly again)
			if budget.revision_of:
				budget.set("budget_distribution", [])
			budget.save() if not budget.is_new() else budget.insert()
		budget.submit()
		budget.add_comment("Info", _("Budget Plan {0}").format(self.name))
		return budget.name

	def adopts(self, name, row, controls):
		"""The budget is the plan's already: the same amount, actions and months (even, or the plan's
		percentages)."""
		budget = frappe.get_doc("Budget", name)
		same = (
			flt(budget.budget_amount) == flt(row.amount)
			and budget.from_fiscal_year == self.fiscal_year == budget.to_fiscal_year
			and budget.distribution_frequency == "Monthly"
			# (an action where it does not apply is not compared)
			and all(
				(budget.get(check) or 0) == controls[check]
				and (not controls[check] or (budget.get(annual) == controls[annual] and budget.get(monthly) == controls[monthly]))
				for _label, check, annual, monthly in CONTROLS
			)
		)
		if not same:
			return False
		if self.distribution == "Custom":
			percents = [flt(r.percent, 3) for r in budget.budget_distribution]
			return not budget.distribute_equally and percents == [flt(r.percent, 3) for r in self.periods]
		return bool(budget.distribute_equally)

	def set_months(self, budget):
		"""The plan's percentage of each month, its amount of the budget's (the last month the rest: no
		rounding lost)."""
		budget.set("budget_distribution", [])
		amount = flt(budget.budget_amount)
		given = 0
		for i, row in enumerate(self.periods):
			value = flt(amount * flt(row.percent) / 100, 3) if i < len(self.periods) - 1 else flt(amount - given, 3)
			given += value
			budget.append("budget_distribution", {"start_date": row.start_date, "end_date": row.end_date, "percent": row.percent, "amount": value})

	def on_cancel(self):
		# the budgets it made (as they are now: a later revision of them too) cancelled; the ones it took as they
		# were (made before it) only untagged
		for row in self.accounts:
			for name in frappe.get_all("Budget", {"budget_plan": self.name, "account": row.account, "docstatus": 1}, pluck="name"):
				budget = frappe.get_doc("Budget", name)
				if get_datetime(budget.creation) < get_datetime(self.creation):
					frappe.db.set_value("Budget", name, "budget_plan", None)
					continue
				budget.flags.ignore_permissions = True
				budget.flags.ignore_links = True
				budget.cancel()

	@frappe.whitelist()
	def get_existing_budgets(self):
		"""The cost center's budgets of the year (submitted): their accounts and amounts, for a plan to start
		from."""
		start, end = frappe.db.get_value("Fiscal Year", self.fiscal_year, ["year_start_date", "year_end_date"])
		return frappe.get_all(
			"Budget",
			filters={
				"company": self.company,
				"budget_against": "Cost Center",
				"cost_center": self.cost_center,
				"docstatus": 1,
				"budget_start_date": ["<=", end],
				"budget_end_date": [">=", start],
			},
			fields=["account", "budget_amount as amount", "name as budget"] + [field for _label, *fields in CONTROLS for field in fields],
			order_by="account",
		)


def months_of(fiscal_year):
	"""(start, end, label) of each month of a fiscal year."""
	start, end = frappe.db.get_value("Fiscal Year", fiscal_year, ["year_start_date", "year_end_date"])
	start, end = getdate(start), getdate(end)
	months, current = [], get_first_day(start)
	while current <= end:
		months.append((max(current, start), min(get_last_day(current), end), formatdate(current, "MMM yyyy")))
		current = add_months(current, 1)
	return months


@frappe.whitelist()
def get_months(fiscal_year: str) -> list:
	"""For the form: the fiscal year's months (Custom)."""
	frappe.has_permission("Budget Plan", "read", throw=True)
	return [{"period": label, "start_date": start, "end_date": end} for start, end, label in months_of(fiscal_year)]
