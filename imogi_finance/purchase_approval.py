"""Approval of purchases: a Request for Quotation (Auto Trust's purchase request), a Supplier Quotation (a
vendor's own offer), or a Purchase Order.

The purchase line of the Approval Setting nearest to its cost center (approval.get_setting) holds its approvers, up to three, each for the amounts in
his range. A
purchase is approved once: on its Request for Quotation, when submitted; a Purchase Order made from an
approved one is approved with it, one made without (or from one approved before there was a setting) goes
through the approvers itself - a Supplier Quotation always goes through them itself, the same way, since
nothing is ever made *from* one the way a Purchase Order can be made from an already-approved Request for
Quotation. Until approved, no Purchase Order is made from the Request for Quotation, and nothing is
received, invoiced or paid against the Purchase Order. The route itself is approval.py's (the Expense
Request's), kept in the document's approval_status.
"""

import frappe
from frappe import _
from frappe.utils import flt

from imogi_finance import approval

DOCTYPES = ("Request for Quotation", "Purchase Order", "Supplier Quotation")


def cost_center_of(doc):
	"""The cost center a purchase is approved by: the document's own, else otobitz_integration's own per-branch
	one (custom_cost_center_cabang - Purchase Order already carries this field, never actually read here before;
	Supplier Quotation gets it too, see setup.py), else its lines' (a Request for Quotation's lines have their
	branch's, see Auto Trust's set_item_cost_centers), else the branch's."""
	cost_center = (
		doc.get("cost_center")
		or doc.get("custom_cost_center_cabang")
		or next((row.cost_center for row in doc.get("items") or [] if row.get("cost_center")), None)
	)
	if not cost_center and doc.get("operating_unit") and frappe.get_meta("Branch").has_field("cost_center"):
		cost_center = frappe.db.get_value("Branch", doc.operating_unit, "cost_center")
	return cost_center


def start(doc, method=None):
	"""On submit: approved with its Request for Quotation (a Purchase Order made from an approved one), else the
	route of its cost center's setting for its amount (none in range: approved at once)."""
	request = doc.get("request_for_quotation") if doc.doctype == "Purchase Order" else None
	if request and frappe.db.get_value("Request for Quotation", request, "approval_status") == "Approved":
		approved_with(doc, request)
		return
	cost_center = cost_center_of(doc)
	setting = approval.get_setting(cost_center, approval.PURCHASE)
	line = setting and next(iter(approval.lines_of(setting, approval.PURCHASE)), None)
	if not line:
		frappe.throw(
			_("No active Approval Setting with a purchase (RFQ/PO) line for Cost Center {0} or a group above it (up to the company). Ask your purchase manager to set up its approvers.").format(
				frappe.bold(cost_center or _("(none)"))
			),
			title=_("No Approval Setting"),
		)
	approval.begin(doc, setting, approval.levels_for(line, flt(doc.grand_total)))


def approved_with(doc, request):
	"""A Purchase Order approved on its Request for Quotation: its route and approvals as they were there."""
	source = frappe.db.get_value(
		"Request for Quotation",
		request,
		["approval_setting", *[f"level_{level}_{field}" for level in approval.LEVELS for field in ("user", "approved_on")]],
		as_dict=True,
	)
	doc.update(source)
	doc.current_level = 0
	doc.approval_status = "Approved"


def cancel(doc, method=None):
	approval.close_all(doc)


def check_purchase_order(doc, method=None):
	"""A receipt / invoice of a Purchase Order not approved yet (or rejected): refused."""
	orders = {row.purchase_order for row in doc.get("items") or [] if row.get("purchase_order")}
	for order in orders:
		status = frappe.db.get_value("Purchase Order", order, "approval_status")
		if status in ("Pending Approval", "Rejected"):
			frappe.throw(
				_("Purchase Order {0} is {1}: it is received / invoiced once approved.").format(frappe.bold(order), _(status).lower()),
				title=_("Not Approved"),
			)


def check_request(source_name):
	"""A Purchase Order made from a Request for Quotation: once it is approved."""
	status = frappe.db.get_value("Request for Quotation", source_name, "approval_status")
	if status in ("Pending Approval", "Rejected"):
		frappe.throw(
			_("Request for Quotation {0} is {1}: its Purchase Order is made once approved.").format(frappe.bold(source_name), _(status).lower()),
			title=_("Not Approved"),
		)


def document(doctype, name):
	if doctype not in DOCTYPES:
		frappe.throw(_("No approval for {0}.").format(doctype))
	return frappe.get_doc(doctype, name)


@frappe.whitelist()
def approve(doctype: str, name: str):
	approval.approve(document(doctype, name))


@frappe.whitelist()
def reject(doctype: str, name: str, reason: str):
	approval.reject(document(doctype, name), reason)
