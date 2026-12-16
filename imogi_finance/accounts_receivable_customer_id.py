import frappe


def apply():
	"""Add a "Customer ID" column (custom_otobitz_customer_id) to both the standard
	Accounts Receivable report AND its sibling Accounts Receivable Summary report,
	right after "Party" - same monkeypatch pattern as deferred_expense_posting_day.apply(),
	for the same reason: these are erpnext's own report modules, not something hooks.py's
	declarative content can reach into.

	Confirmed live (2026-12-16): the Summary report has its own, separate execute()
	(AccountsReceivableSummary.run(), not accounts_receivable.execute()) - patching
	only the detail report left the Customer ID column missing from Summary, which is
	the report Finance actually opens day-to-day to look up a customer's balance. Both
	patches share _add_customer_id_column() below so a third report added later only
	needs to supply its own (columns, data) and which rows are Customer rows - the
	lookup/stamp/column-insert logic itself is never duplicated again.

	Row shapes differ between the two reports, which is why each patch builds its own
	customer_party_names set instead of sharing one piece of filtering logic: the detail
	report's rows carry a party_type per row ("Customer" vs "Supplier", since Payable
	rows can appear in the same result depending on filters), while the Summary report's
	own execute() hardcodes account_type="Receivable" and its rows carry no party_type
	field at all (every row is a Customer row by construction)."""
	import erpnext.accounts.report.accounts_receivable.accounts_receivable as accounts_receivable
	import erpnext.accounts.report.accounts_receivable_summary.accounts_receivable_summary as accounts_receivable_summary

	_apply_to_detail_report(accounts_receivable)
	_apply_to_summary_report(accounts_receivable_summary)


def _apply_to_detail_report(accounts_receivable) -> None:
	if getattr(accounts_receivable.execute, "__imf_customer_id_patch__", False):
		return

	original = accounts_receivable.execute

	def execute(filters=None):
		columns, data, message, chart, report_summary, skip_total_row = original(filters)

		if (filters or {}).get("account_type", "Receivable") != "Receivable":
			return columns, data, message, chart, report_summary, skip_total_row

		customer_party_names = {
			row["party"] for row in data if row.get("party_type") == "Customer" and row.get("party")
		}
		_add_customer_id_column(columns, data, customer_party_names)

		return columns, data, message, chart, report_summary, skip_total_row

	execute.__imf_customer_id_patch__ = True
	accounts_receivable.execute = execute


def _apply_to_summary_report(accounts_receivable_summary) -> None:
	if getattr(accounts_receivable_summary.execute, "__imf_customer_id_patch__", False):
		return

	original = accounts_receivable_summary.execute

	def execute(filters=None):
		columns, data = original(filters)

		# Summary's own execute() hardcodes account_type="Receivable" - every row here
		# is always a Customer row, unlike the detail report above.
		customer_party_names = {row["party"] for row in data if row.get("party")}
		_add_customer_id_column(columns, data, customer_party_names)

		return columns, data

	execute.__imf_customer_id_patch__ = True
	accounts_receivable_summary.execute = execute


def _add_customer_id_column(columns, data, customer_party_names) -> None:
	customer_ids = (
		frappe._dict(
			frappe.get_all(
				"Customer",
				filters={"name": ["in", list(customer_party_names)]},
				fields=["name", "custom_otobitz_customer_id"],
				as_list=True,
			)
		)
		if customer_party_names
		else {}
	)
	for row in data:
		party = row.get("party")
		if party in customer_party_names:
			row["customer_id"] = customer_ids.get(party) or ""

	party_idx = next((i for i, col in enumerate(columns) if col.get("fieldname") == "party"), None)
	if party_idx is not None and not any(col.get("fieldname") == "customer_id" for col in columns):
		columns.insert(
			party_idx + 1,
			dict(label=frappe._("Customer ID"), fieldname="customer_id", fieldtype="Data", width=120),
		)
