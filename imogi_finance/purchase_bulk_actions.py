# Copyright (c) 2026, Otoexpert and contributors
# For license information, please see license.txt

"""Bulk "merge many into one" actions for Purchase Order -> Purchase Invoice
and Purchase Invoice -> Payment Entry, both requested the same shape: select
several rows in a list view, get back ONE document that references all of
them, instead of ERPNext's own stock bulk action (see
erpnext/public/js/bulk_transaction_processing.js + erpnext/utilities/
bulk_transaction.py), which only ever loops the selection into one target
document PER source row.

Both only ever make sense for a single counterparty (a Payment Entry/Purchase
Invoice has exactly one `supplier` field - there's nowhere to put a second
one), so both require every selected row to share the same Supplier up
front rather than silently picking one or splitting the result.
"""

import json

import frappe
from frappe import _


def _as_list(value) -> list[str]:
	if isinstance(value, str):
		value = json.loads(value)
	return list(value or [])


@frappe.whitelist()
def bulk_create_purchase_invoice(purchase_orders) -> str:
	"""One Purchase Invoice carrying every item from every selected Purchase
	Order - mapped from each Purchase Order's own Purchase Receipt, not the
	Purchase Order itself: every Purchase Order this site creates is forced to
	status="Closed" right after submit (deliberately - see
	otobitz_integration's own create_purchase_order() comment), and mapping a
	Purchase Invoice item straight off a Closed Purchase Order is a hard
	erpnext validation error (BuyingController.check_purchase_order_on_hold_or_
	close, via PurchaseInvoice.validate()) - confirmed live. That same check
	skips itself when the item already carries a purchase_receipt reference
	(exclude_if_field="purchase_receipt" in erpnext's own call), which is
	exactly what mapping from the Receipt instead naturally sets. Every
	Purchase Order synced here already has one (custom_linked_purchase_order on
	Purchase Receipt - see otobitz_integration's dashboard_overrides.py).

	get_mapped_doc's "pass the previous call's Document back in as target_doc"
	pattern (erpnext.stock.doctype.purchase_receipt.purchase_receipt.
	make_purchase_invoice already supports this) is what makes the merge work -
	called once per selected Purchase Order's Receipt instead of once total."""
	purchase_orders = _as_list(purchase_orders)
	if not purchase_orders:
		frappe.throw(_("Pilih minimal satu Purchase Order."))

	rows = frappe.get_all(
		"Purchase Order",
		filters={"name": ["in", purchase_orders]},
		fields=["name", "supplier", "docstatus"],
	)
	if len(rows) != len(purchase_orders):
		frappe.throw(_("Salah satu Purchase Order yang dipilih tidak ditemukan."))
	if any(r.docstatus != 1 for r in rows):
		frappe.throw(_("Semua Purchase Order harus berstatus Submitted."))

	suppliers = {r.supplier for r in rows}
	if len(suppliers) > 1:
		frappe.throw(
			_("Semua Purchase Order yang digabung harus dari Supplier yang sama. Ditemukan: {0}").format(
				", ".join(sorted(suppliers))
			)
		)

	receipt_by_po = {}
	for po_name in purchase_orders:
		receipt_name = frappe.db.get_value("Purchase Receipt", {"custom_linked_purchase_order": po_name, "docstatus": 1})
		if not receipt_name:
			frappe.throw(
				_("Purchase Order {0} belum punya Purchase Receipt - Bill tidak bisa dibuat sebelum barang/jasa diterima.").format(
					po_name
				)
			)
		receipt_by_po[po_name] = receipt_name

	from erpnext.stock.doctype.purchase_receipt.purchase_receipt import make_purchase_invoice

	target_doc = None
	for po_name in purchase_orders:
		target_doc = make_purchase_invoice(receipt_by_po[po_name], target_doc)

	target_doc.insert(ignore_permissions=False)
	frappe.db.commit()
	return target_doc.name


@frappe.whitelist()
def bulk_create_payment_entry(purchase_invoices) -> str:
	"""One Payment Entry referencing every selected Purchase Invoice -
	get_payment_entry() (the same builder the form's own "Create > Payment"
	button calls) already sets up party/company/bank/account correctly from
	one source document; this reuses it for the first invoice, then rebuilds
	the references table to cover every invoice selected, using the exact
	same reference-row shape get_payment_entry() itself appends for a plain
	Purchase Invoice (see payment_entry.py's own `else` branch building
	reference_doctype/reference_name/bill_no/due_date/total_amount/
	outstanding_amount/allocated_amount) - then reruns set_missing_values()/
	set_missing_ref_details() so account/exchange_rate etc. are filled in for
	every row, not just the one get_payment_entry() itself added."""
	purchase_invoices = _as_list(purchase_invoices)
	if not purchase_invoices:
		frappe.throw(_("Pilih minimal satu Purchase Invoice."))

	rows = frappe.get_all(
		"Purchase Invoice",
		filters={"name": ["in", purchase_invoices]},
		fields=["name", "supplier", "docstatus", "outstanding_amount", "grand_total", "bill_no", "due_date"],
	)
	if len(rows) != len(purchase_invoices):
		frappe.throw(_("Salah satu Purchase Invoice yang dipilih tidak ditemukan."))
	if any(r.docstatus != 1 for r in rows):
		frappe.throw(_("Semua Purchase Invoice harus berstatus Submitted."))
	if any(frappe.utils.flt(r.outstanding_amount) <= 0 for r in rows):
		frappe.throw(_("Semua Purchase Invoice yang dipilih harus masih punya sisa tagihan (outstanding)."))

	suppliers = {r.supplier for r in rows}
	if len(suppliers) > 1:
		frappe.throw(
			_("Semua Purchase Invoice yang digabung harus dari Supplier yang sama. Ditemukan: {0}").format(
				", ".join(sorted(suppliers))
			)
		)

	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

	pe = get_payment_entry("Purchase Invoice", rows[0].name)
	pe.references = []

	total_allocated = 0
	for r in rows:
		pe.append(
			"references",
			{
				"reference_doctype": "Purchase Invoice",
				"reference_name": r.name,
				"bill_no": r.bill_no,
				"due_date": r.due_date,
				"total_amount": r.grand_total,
				"outstanding_amount": r.outstanding_amount,
				"allocated_amount": r.outstanding_amount,
			},
		)
		total_allocated += frappe.utils.flt(r.outstanding_amount)

	pe.paid_amount = total_allocated
	pe.received_amount = total_allocated
	pe.set_missing_values()
	pe.set_missing_ref_details()
	pe.set_exchange_rate()
	pe.set_amounts()

	pe.insert(ignore_permissions=False)
	frappe.db.commit()
	return pe.name
