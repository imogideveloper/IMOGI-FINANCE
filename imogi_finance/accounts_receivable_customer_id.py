import frappe


def apply():
	"""Add a "Customer ID" column (custom_otobitz_customer_id) to the standard Accounts
	Receivable report, right after "Party" - same monkeypatch pattern as
	deferred_expense_posting_day.apply(), for the same reason: this is erpnext's own
	report module, not something hooks.py's declarative content can reach into.
	"""
	import erpnext.accounts.report.accounts_receivable.accounts_receivable as accounts_receivable

	if getattr(accounts_receivable.execute, "__imf_customer_id_patch__", False):
		return

	original = accounts_receivable.execute

	def execute(filters=None):
		columns, data, message, chart, report_summary, skip_total_row = original(filters)

		if (filters or {}).get("account_type", "Receivable") != "Receivable":
			return columns, data, message, chart, report_summary, skip_total_row

		party_names = {
			row["party"] for row in data if row.get("party_type") == "Customer" and row.get("party")
		}
		customer_ids = (
			frappe._dict(
				frappe.get_all(
					"Customer",
					filters={"name": ["in", list(party_names)]},
					fields=["name", "custom_otobitz_customer_id"],
					as_list=True,
				)
			)
			if party_names
			else {}
		)
		for row in data:
			if row.get("party_type") == "Customer" and row.get("party"):
				row["customer_id"] = customer_ids.get(row["party"]) or ""

		party_idx = next((i for i, col in enumerate(columns) if col.get("fieldname") == "party"), None)
		if party_idx is not None and not any(col.get("fieldname") == "customer_id" for col in columns):
			columns.insert(
				party_idx + 1,
				dict(label=frappe._("Customer ID"), fieldname="customer_id", fieldtype="Data", width=120),
			)

		return columns, data, message, chart, report_summary, skip_total_row

	execute.__imf_customer_id_patch__ = True
	accounts_receivable.execute = execute
