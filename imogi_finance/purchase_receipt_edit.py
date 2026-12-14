import frappe
from frappe import _
from frappe.utils import flt


def _blocking_purchase_invoices(purchase_receipt):
	"""Submitted (non-cancelled) Purchase Invoices already made from this receipt, if any."""
	pi_rows = frappe.get_all(
		"Purchase Invoice Item", filters={"purchase_receipt": purchase_receipt}, fields=["parent"]
	)
	if not pi_rows:
		return []
	return frappe.get_all(
		"Purchase Invoice",
		filters={"name": ["in", [r.parent for r in pi_rows]], "docstatus": ["!=", 2]},
		pluck="name",
	)


@frappe.whitelist()
def has_linked_purchase_invoice(purchase_receipt):
	"""Whether editing is blocked - lets the form hide the "Edit Harga" button up front instead
	of only rejecting it after the user already opened the dialog and picked new rates."""
	return bool(_blocking_purchase_invoices(purchase_receipt))


@frappe.whitelist()
def edit_rates(purchase_receipt, items):
	"""Correct the rate of one or more items on an already-submitted Purchase Receipt.

	ERPNext has no "Update Items" for Purchase Receipt (only Purchase Order / Sales Order) -
	the only sanctioned way to change a rate on a submitted one is cancel + amend, which this
	does under the hood: cancel (properly reposts stock/GL through the real controller, not a
	raw DB edit), copy into a fresh amended document with the corrected rates, submit it.

	Blocked once a Purchase Invoice already exists against this receipt (not cancelled) -
	ERPNext itself does not stop you from cancelling a Purchase Receipt out from under a
	submitted Purchase Invoice, which would leave that Invoice pointing at a cancelled document.

	items: list of {"idx": <row idx>, "rate": <new rate>} - keyed by idx, not row name, since
	copy_doc() (used for the amendment) regenerates every child row's name.
	"""
	items = frappe.parse_json(items) if isinstance(items, str) else items
	rate_by_idx = {int(d["idx"]): flt(d["rate"]) for d in items}

	pr = frappe.get_doc("Purchase Receipt", purchase_receipt)
	if pr.docstatus != 1:
		frappe.throw(_("Purchase Receipt {0} is not submitted.").format(purchase_receipt))

	blocking = _blocking_purchase_invoices(pr.name)
	if blocking:
		frappe.throw(
			_(
				"Harga tidak bisa diubah: sudah ada Purchase Invoice ({0}) yang dibuat dari"
				" Purchase Receipt ini."
			).format(", ".join(blocking))
		)

	pr.cancel()
	frappe.db.commit()

	amended = frappe.copy_doc(pr)
	amended.amended_from = pr.name
	amended.name = None
	for row in amended.items:
		if row.idx in rate_by_idx:
			row.rate = rate_by_idx[row.idx]

	amended.insert(ignore_permissions=True)
	amended.submit()
	frappe.db.commit()

	return amended.name
