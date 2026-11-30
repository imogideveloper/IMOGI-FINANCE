# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""Bukti Potong register: one row per income tax withholding (PPh 23, PPh 4 ayat 2...), made from where it happens,
the user then filling in its Bukti Potong (number, date, file):

- Out: withheld by us from a supplier, on a submitted Purchase Invoice (ERPNext's Tax Withholding Entries of it): its
  category, DPP (taxable amount), rate and amount; the Bukti Potong is ours to issue (Coretax).
- In: withheld from us by a customer on a payment (record_in, called by the app that settles the payment's
  difference, e.g. auto_trust's Payment Entry > Selisih Pembayaran > PPh 23): the Bukti Potong is theirs, received.

Its source cancelled, the row is Cancelled (kept, with what was filled in)."""

import frappe
from frappe.utils import flt, getdate

REGISTER = "Bukti Potong"


def tax_period(date):
	return getdate(date).strftime("%Y-%m") if date else None


def upsert(source_doctype, source_name, source_row, values):
	"""The register's row of a withholding (by its source and its row there), made or brought up to date; the
	Bukti Potong filled in already is kept unless given again."""
	if not frappe.db.exists("DocType", REGISTER):
		return None
	name = frappe.db.get_value(
		REGISTER, {"source_doctype": source_doctype, "source_name": source_name, "source_row": source_row}, "name"
	)
	doc = frappe.get_doc(REGISTER, name) if name else frappe.new_doc(REGISTER)
	if not values.get("bupot_no"):
		values.pop("bupot_no", None)
		values.pop("bupot_date", None)
	doc.update(values)
	doc.update({"source_doctype": source_doctype, "source_name": source_name, "source_row": source_row})
	if doc.status == "Cancelled":
		doc.status = "Pending"
	doc.tax_period = tax_period(doc.transaction_date)
	doc.flags.ignore_permissions = True
	doc.save()
	return doc.name


def cancel_for(source_doctype, source_name, keep_rows=None):
	"""The rows of a source cancelled (or of its rows no longer withholding: those not in keep_rows)."""
	if not frappe.db.exists("DocType", REGISTER):
		return
	for row in frappe.get_all(REGISTER, {"source_doctype": source_doctype, "source_name": source_name}, ["name", "source_row"]):
		if keep_rows is not None and row.source_row in keep_rows:
			continue
		frappe.db.set_value(REGISTER, row.name, "status", "Cancelled", update_modified=True)


def tax_name(category):
	"""A withholding category's tax ("PPh 23 - Jasa 2%" -> "PPh 23")."""
	return (category or "").split(" - ")[0].strip() or category


# ---- Out: a supplier's invoice (doc_events) ------------------------------------------------------------------------
def purchase_invoice_changed(doc, method=None):
	if method == "on_cancel":
		return cancel_for("Purchase Invoice", doc.name)
	rows = [
		row
		for row in doc.get("tax_withholding_entries") or []
		if flt(row.withholding_amount)
		and (row.withholding_doctype or "Purchase Invoice") == "Purchase Invoice"
		and (row.withholding_name or doc.name) == doc.name
	]
	for row in rows:
		account = frappe.db.get_value(
			"Tax Withholding Account", {"parent": row.tax_withholding_category, "company": doc.company}, "account"
		)
		upsert(
			"Purchase Invoice",
			doc.name,
			row.name,
			{
				"direction": "Out",
				"company": doc.company,
				"transaction_date": row.withholding_date or doc.posting_date,
				"tax_type": tax_name(row.tax_withholding_category),
				"party_type": "Supplier",
				"party": doc.supplier,
				"party_name": doc.supplier_name,
				"tax_id": row.tax_id or frappe.db.get_value("Supplier", doc.supplier, "tax_id"),
				"dpp": flt(row.taxable_amount),
				"rate": flt(row.tax_rate),
				"tax_amount": flt(row.withholding_amount),
				"account": account,
				"invoice_doctype": "Purchase Invoice",
				"invoice": doc.name,
			},
		)
	cancel_for("Purchase Invoice", doc.name, keep_rows={row.name for row in rows})


# ---- In: a customer's payment ----------------------------------------------------------------------------------------
def record_in(payment_entry, row, tax_type, rate, bupot_no=None, bupot_date=None):
	"""A customer's withholding on a submitted Payment Entry (one of its deduction rows): DPP the amount over the rate,
	the invoice the first Sales Invoice it pays."""
	invoice = next((ref.reference_name for ref in payment_entry.references if ref.reference_doctype == "Sales Invoice"), None)
	return upsert(
		"Payment Entry",
		payment_entry.name,
		row.name,
		{
			"direction": "In",
			"company": payment_entry.company,
			"transaction_date": payment_entry.posting_date,
			"tax_type": tax_type,
			"party_type": "Customer",
			"party": payment_entry.party,
			"party_name": payment_entry.party_name,
			"tax_id": frappe.db.get_value("Customer", payment_entry.party, "tax_id"),
			"dpp": flt(row.amount) * 100 / flt(rate) if flt(rate) else 0,
			"rate": flt(rate),
			"tax_amount": flt(row.amount),
			"account": row.account,
			"invoice_doctype": "Sales Invoice" if invoice else None,
			"invoice": invoice,
			"bupot_no": bupot_no,
			"bupot_date": bupot_date,
		},
	)
