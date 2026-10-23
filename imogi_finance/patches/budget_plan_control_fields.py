import frappe


def execute():
	"""Budget Plan's control actions as the Budget's own fields: its Annual / Monthly Action and Also on Purchase
	Order (kept in the table until now) on Actual Expenses and, where it applied, on Purchase Order."""
	columns = frappe.db.get_table_columns("Budget Plan")
	if "annual_action" not in columns:
		return
	for plan in frappe.db.sql(
		"select name, annual_action, monthly_action, apply_on_purchase_order from `tabBudget Plan`", as_dict=True
	):
		po = 1 if plan.apply_on_purchase_order else 0
		frappe.db.set_value(
			"Budget Plan",
			plan.name,
			{
				"applicable_on_booking_actual_expenses": 1,
				"action_if_annual_budget_exceeded": plan.annual_action,
				"action_if_accumulated_monthly_budget_exceeded": plan.monthly_action,
				"applicable_on_purchase_order": po,
				"action_if_annual_budget_exceeded_on_po": plan.annual_action if po else None,
				"action_if_accumulated_monthly_budget_exceeded_on_po": plan.monthly_action if po else None,
				"applicable_on_material_request": 0,
				"applicable_on_cumulative_expense": 0,
			},
			update_modified=False,
		)
