"""custom_payment_state on Sales Invoice / Purchase Invoice: the 3-state
progression Odoo itself ships (payment_state: not_paid / in_payment / paid)
that plain ERPNext has no equivalent for - confirmed live: the Sales Invoice
list's own "Filter Date Sales Invoice" client script formatter already
anticipated this exact gap ("Odoo 'In Payment' has no ERPNext equivalent, so
it never shows").

Not Paid: nothing has ever been allocated against this invoice at all.
In Payment: something has (at least one Payment Entry references it), but at
	least one of those Payment Entries hasn't been bank-reconciled yet (its
	own clearance_date is still empty) - "paid" in the sense that money
	changed hands, same as Odoo's own in_payment, but not yet matched
	against the real bank statement via the Bank Reconciliation Tool.
Paid: fully allocated (outstanding_amount <= 0) AND every Payment Entry
	covering it has a clearance_date - bank-reconciled, not just allocated.

Stored (not computed purely client-side in the list view) because the Bank
Reconciliation Tool's own update_clearance_date()/clear_clearing_date()
write clearance_date via a raw frappe.db.set_value()/db_set() - deliberately,
for bulk-reconciliation performance - which never fires a document's own
hooks, so the list view can't just join Payment Entry Reference + Payment
Entry's clearance_date live per row without a dedicated recompute step wired
to that same raw write (see payment_state_bank_reconciliation.py's own
monkeypatch for that half)."""

import frappe
from frappe.utils import flt

PAYMENT_STATE_FIELD = "custom_payment_state"
INVOICE_DOCTYPES = ("Sales Invoice", "Purchase Invoice")


def recompute_payment_state(doctype: str, name: str) -> None:
	info = frappe.db.get_value(doctype, name, ["docstatus", "outstanding_amount", "grand_total"], as_dict=True)
	if not info or info.docstatus != 1:
		state = ""
	else:
		pe_names = frappe.get_all(
			"Payment Entry Reference",
			filters={"reference_doctype": doctype, "reference_name": name},
			pluck="parent",
			distinct=True,
		)
		if not pe_names:
			state = "Not Paid"
		else:
			cleared_rows = frappe.get_all(
				"Payment Entry", filters={"name": ["in", pe_names], "docstatus": 1}, fields=["clearance_date"]
			)
			all_cleared = bool(cleared_rows) and all(row.clearance_date for row in cleared_rows)
			state = "Paid" if (flt(info.outstanding_amount) <= 0 and all_cleared) else "In Payment"

	if frappe.db.get_value(doctype, name, PAYMENT_STATE_FIELD) != state:
		frappe.db.set_value(doctype, name, PAYMENT_STATE_FIELD, state, update_modified=False)


def recompute_for_invoice(doc, method=None):
	"""doc_events hook: Sales Invoice / Purchase Invoice's own submit/cancel/
	update_after_submit - a return/credit note, a write-off, ... can change
	outstanding_amount without ever touching a Payment Entry."""
	recompute_payment_state(doc.doctype, doc.name)


def recompute_for_payment_entry(doc, method=None):
	"""doc_events hook: a Payment Entry's own submit/cancel/update_after_submit
	(the latter is what a submitted Payment Entry's own .save() actually
	triggers - including every reconcile() call the Payment Reconciliation
	tool makes, e.g. booking_advance_reconciliation.py's own calls) changes
	every invoice it references, not just one."""
	recompute_for_payment_entry_by_name(doc.name)


def recompute_for_payment_entry_by_name(name: str) -> None:
	rows = frappe.get_all(
		"Payment Entry Reference",
		filters={"parent": name, "reference_doctype": ["in", INVOICE_DOCTYPES]},
		fields=["reference_doctype", "reference_name"],
	)
	seen = set()
	for row in rows:
		key = (row.reference_doctype, row.reference_name)
		if key not in seen:
			seen.add(key)
			recompute_payment_state(*key)


@frappe.whitelist()
def backfill_payment_state(doctype: str | None = None) -> dict:
	"""One-off: custom_payment_state is a brand new field - every existing
	submitted invoice needs it computed at least once; every NEW change from
	here on is kept current by the doc_events hooks (recompute_for_invoice/
	recompute_for_payment_entry) and the Bank Reconciliation Tool monkeypatch
	instead."""
	frappe.only_for("System Manager")
	doctypes = [doctype] if doctype else list(INVOICE_DOCTYPES)
	report = {}
	for dt in doctypes:
		names = frappe.get_all(dt, filters={"docstatus": 1}, pluck="name")
		for name in names:
			recompute_payment_state(dt, name)
		frappe.db.commit()
		report[dt] = len(names)
	return report
