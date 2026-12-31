# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""A Link field's list tells its documents apart by itself: date, amount, whose it is and how it stands, so nobody opens another page to
see which one to choose (user 2026-12-31; plan-pilihan-dijelaskan-global.md).

Frappe's own search (search_link, search_widget: hooks.py override_whitelisted_methods) finds and limits as it always does; what it
found is told here, as `told`: [beside the name, beside that, under it] (public/js/link_told.js). Its `description` stays Frappe's: the
phone app and CRM read it. Read as the user: what they may not read is not told."""

import functools
import re

import frappe
from frappe import _
from frappe.desk import search
from frappe.utils import cint, cstr, escape_html, flt, fmt_money, formatdate

# more at once is a whole list (a report's filter), not a choice being made
MOST = 60
# (queries that tell their own: customer_guarantee.told)
OWN = ("imogi_finance.cg_clearing.", "imogi_finance.cg_special.", "imogi_finance.customer_guarantee.")
PLATE = "custom_plat_nomor"
TOTAL = ("rounded_total", "grand_total")

# doctype: its date, its amount (the first there is), what is left of it, whatever else tells it apart; a field a site does not have is
# left out. No amount on the payroll's: what someone earns is not for a list.
DOCUMENTS = {
	"Sales Order": {"date": "transaction_date", "amount": TOTAL, "more": ("customer_name", PLATE)},
	"Sales Invoice": {"date": "posting_date", "amount": TOTAL, "left": "outstanding_amount", "more": ("customer_name", PLATE)},
	"POS Invoice": {"date": "posting_date", "amount": TOTAL, "left": "outstanding_amount", "more": ("customer_name",)},
	"Quotation": {"date": "transaction_date", "amount": TOTAL, "more": ("customer_name",)},
	"Delivery Note": {"date": "posting_date", "amount": TOTAL, "more": ("customer_name",)},
	"Purchase Order": {"date": "transaction_date", "amount": TOTAL, "more": ("supplier_name",)},
	"Purchase Invoice": {"date": "posting_date", "amount": TOTAL, "left": "outstanding_amount", "more": ("supplier_name", "bill_no")},
	"Purchase Receipt": {"date": "posting_date", "amount": TOTAL, "more": ("supplier_name", "supplier_delivery_note")},
	"Supplier Quotation": {"date": "transaction_date", "amount": TOTAL, "more": ("supplier_name",)},
	"Request for Quotation": {"date": "transaction_date", "more": ("title",)},
	"Material Request": {"date": "transaction_date", "more": ("material_request_type", "title")},
	"Stock Entry": {"date": "posting_date", "amount": ("total_amount", "total_outgoing_value", "total_incoming_value"), "more": ("stock_entry_type", "remarks")},
	"Payment Entry": {"date": "posting_date", "amount": ("paid_amount",), "more": ("payment_type", "party_name", "mode_of_payment", "reference_no")},
	"Payment Request": {"date": "transaction_date", "amount": ("grand_total",), "left": "outstanding_amount", "more": ("party_name", "reference_name")},
	"Journal Entry": {"date": "posting_date", "amount": ("total_debit",), "more": ("voucher_type", "user_remark", "cheque_no")},
	"Bank Transaction": {"date": "date", "amount": ("deposit", "withdrawal"), "left": "unallocated_amount", "more": ("bank_party_name", "description", "bank_account")},
	"Expense Request": {"date": "request_date", "amount": ("grand_total",), "more": ("supplier_name", "supplier_invoice_no")},
	"Administrative Payment Voucher": {"date": "posting_date", "amount": ("total",), "more": ("party_name", "reason")},
	"Transfer Application": {"date": "posting_date", "amount": ("total",), "more": ("purpose", "remarks")},
	"Internal Charge": {"date": "posting_date", "amount": ("total",), "more": ("reason", "reference_name")},
	"Internal Charge Request": {"date": "posting_date", "amount": ("total_amount",)},
	"Customer Receipt": {"date": "posting_date", "amount": ("total_amount",), "left": "outstanding_amount", "more": ("customer_name", "customer_ref")},
	"Accrual Register": {"date": "posting_date", "amount": ("amount",), "left": "outstanding_accrual", "more": ("service_name", "supplier", "branch")},
	"Accrual Release Request": {"date": "posting_date", "amount": ("release_amount",), "more": ("service_name", "branch", "reason")},
	"CG Register": {"date": "transaction_date", "amount": ("original_amount",), "left": "outstanding_amount", "more": ("sender_name", "bank_description")},
	"CG Clearing": {"date": "posting_date", "amount": ("clearing_amount",), "more": ("cg_register", "clearing_type", "customer")},
	"Additional Budget Request": {"date": "posting_date", "amount": ("amount",), "more": ("budget_reason", "reason")},
	"Tax Invoice OCR Upload": {"date": "fp_date", "amount": ("ppn",), "more": ("fp_no", "party_name", "seller_name")},
	"Asset": {"date": "purchase_date", "amount": ("total_asset_cost", "net_purchase_amount"), "more": ("item_name", "location")},
	"Employee Advance": {"date": "posting_date", "amount": ("advance_amount",), "more": ("employee_name", "purpose")},
	"Expense Claim": {"date": "posting_date", "amount": ("grand_total",), "more": ("employee_name", "remark")},
	"Salary Slip": {"date": "start_date", "more": ("employee_name", "branch")},
	"Salary Structure Assignment": {"date": "from_date", "more": ("employee_name", "salary_structure")},
	"Payroll Entry": {"date": "start_date", "more": ("branch", "department")},
}  # fmt: skip


# ---- Frappe's search, told


@frappe.whitelist()
def search_link(
	doctype: str,
	txt: str,
	query: str | None = None,
	filters: str | dict | list | None = None,
	page_length: int = 10,
	searchfield: str | None = None,
	reference_doctype: str | None = None,
	ignore_user_permissions: bool = False,
	*,
	link_fieldname: str | None = None,
):
	rows = search.search_link(
		doctype,
		txt,
		query=query,
		filters=filters,
		page_length=page_length,
		searchfield=searchfield,
		reference_doctype=reference_doctype,
		ignore_user_permissions=ignore_user_permissions,
		link_fieldname=link_fieldname,
	)
	if query and query.startswith(OWN):
		for row in rows:
			first, second, *rest = [*row["description"].split(" · "), "", ""][: max(row["description"].count(" · ") + 1, 2)]
			row["told"] = [first, second, " · ".join(rest)]
	else:
		if not query and not cint(ignore_user_permissions):
			rows += also_found(doctype, txt.strip(), filters, cint(page_length) - len(rows), {row["value"] for row in rows})
		found = told(doctype, [row["value"] for row in rows], reference_doctype)
		for row in rows:
			if row["value"] in found:
				row["told"] = found[row["value"]]
	if any(row.get("told") for row in rows):
		# (amounts change: not kept a minute by the browser, as names may be)
		frappe.local.response_headers.set("Cache-Control", "private, no-cache")
	return rows


@frappe.whitelist()
def search_widget(
	doctype: str,
	txt: str,
	query: str | None = None,
	searchfield: str | None = None,
	start: int = 0,
	page_length: int = 10,
	filters: str | None | dict | list = None,
	filter_fields: str | None = None,
	as_dict: bool = False,
	reference_doctype: str | None = None,
	ignore_user_permissions: bool = False,
	*,
	link_fieldname: str | None = None,
	for_link_validation: bool = False,
	query_filters_as_dict: bool = False,
):
	"""(Advanced Search: a name and one line)"""
	rows = search.search_widget(
		doctype,
		txt,
		query,
		searchfield,
		start,
		page_length,
		filters,
		filter_fields,
		as_dict,
		reference_doctype,
		ignore_user_permissions,
		link_fieldname=link_fieldname,
		for_link_validation=for_link_validation,
		query_filters_as_dict=query_filters_as_dict,
	)
	if as_dict or not rows:
		return rows
	if query and query.startswith(OWN):
		# (put on the page as it is)
		return [(row[0], *(escape_html(cstr(part)) for part in row[1:])) for row in rows]
	found = told(doctype, [row[0] for row in rows], reference_doctype)
	title = title_of(doctype)
	line = lambda row: escape_html(" · ".join(filter(None, [cstr(row[1]) if title and row[1] != row[0] else None, *found[row[0]]])))
	return [(row[0], line(row)) if row[0] in found else row for row in rows]


def title_of(doctype):
	meta = frappe.get_meta(doctype)
	return meta.title_field if meta.show_title_field_in_link else None


def harmless(nothing):
	"""What is added to a list never stops it: gone wrong, it is Frappe's own list, and in the Error Log."""

	def outer(func):
		@functools.wraps(func)
		def inner(doctype, *args, **kwargs):
			try:
				return func(doctype, *args, **kwargs)
			except Exception:
				frappe.log_error(f"link_told: {doctype}")
				return nothing()

		return inner

	return outer


@harmless(list)
def also_found(doctype, txt, filters, room, known):
	"""Documents of the same filters found by their amount ("2.000.000"), plate, party or remark, after those Frappe found."""
	about = DOCUMENTS.get(doctype)
	if not about or not txt or room <= 0 or not frappe.has_permission(doctype, "read"):
		return []
	meta = frappe.get_meta(doctype)
	like = [[field, "like", f"%{txt}%"] for field in about.get("more", ()) if (df := meta.get_field(field)) and df.fieldtype in ("Data", "Link", "Small Text", "Text")]
	digits = re.sub(r"[\s.]|^rp", "", re.sub(r",\d{0,2}$", "", txt.lower()))
	if digits.isdigit():
		like += [[field, "=", flt(digits)] for field in (*about.get("amount", ()), about.get("left")) if field and meta.has_field(field)]
	if not like:
		return []
	title = title_of(doctype)
	rows = frappe.get_list(
		doctype, filters=frappe.parse_json(filters) or {}, or_filters=like, fields=["name", *([title] if title else [])], order_by="creation desc", limit_page_length=room + len(known)
	)
	return [{"value": row.name, "label": (title and row.get(title)) or row.name, "description": ""} for row in rows if row.name not in known][:room]


# ---- what is told


@harmless(dict)
def told(doctype, names, reference_doctype=None):
	"""{name: [beside it, beside that, under it]} of those the user may read."""
	teller = MASTERS.get(doctype)
	if not (teller or doctype in DOCUMENTS) or not 0 < len(names) <= MOST or not frappe.has_permission(doctype, "read"):
		return {}
	return teller(names, reference_doctype) if teller else documents(doctype, names)


def read(doctype, names, fields, **values):
	meta = frappe.get_meta(doctype)
	fields = [field for field in dict.fromkeys(fields) if field in ("name", "docstatus") or meta.has_field(field)]
	return frappe.get_list(doctype, filters={"name": ["in", names]}, fields=fields, limit_page_length=0, **values)


def documents(doctype, names):
	about = DOCUMENTS[doctype]
	amounts, left = about.get("amount", ()), about.get("left")
	found = {}
	for row in read(doctype, names, ["name", "docstatus", "status", "currency", about["date"], *amounts, *([left] if left else []), *about.get("more", ())]):
		status = {0: "Draft", 2: "Cancelled"}.get(row.docstatus) if frappe.get_meta(doctype).is_submittable and row.docstatus != 1 else row.get("status")
		status = _(status) if status and status != "Submitted" else ""
		total = next((flt(row.get(field)) for field in amounts if flt(row.get(field))), 0)
		remains = flt(row.get(left)) if left and row.docstatus == 1 else 0
		partly = 0 < remains < total
		more = [row.get(field) for field in about.get("more", ())]
		if amounts:
			second = money(remains if partly else total, row.get("currency"))
			more += [_("sisa dari total {0}").format(money(total, row.get("currency"))) if partly else None, status]
		else:
			second = status
		found[row.name] = [formatdate(row.get(about["date"])) if row.get(about["date"]) else "", second, line(more)]
	return found


def money(amount, currency=None):
	return fmt_money(flt(amount), 0, currency or frappe.db.get_default("currency") or "IDR")


def line(parts):
	return " · ".join(dict.fromkeys(filter(None, (" ".join(cstr(part).split()) for part in parts))))


def owed(invoices, party, names):
	"""{party: how many unpaid invoices, how much}"""
	if not frappe.has_permission(invoices, "read"):
		return {}
	rows = frappe.get_list(
		invoices,
		filters={"docstatus": 1, "is_return": 0, "outstanding_amount": [">", 0], party: ["in", names]},
		fields=[party, {"COUNT": "name", "as": "count"}, {"SUM": "outstanding_amount", "as": "amount"}],
		group_by=party,
		order_by=None,
		limit_page_length=0,
	)
	return {row[party]: row for row in rows}


def customers(names, reference_doctype=None):
	unpaid = owed("Sales Invoice", "customer", names)
	return {
		row.name: [*bill(unpaid.get(row.name), _("{0} belum lunas")), line([row.customer_name if row.customer_name != row.name else None, row.get("custom_otobitz_customer_id"), row.mobile_no])]
		for row in read("Customer", names, ["name", "customer_name", "custom_otobitz_customer_id", "mobile_no"])
	}


def suppliers(names, reference_doctype=None):
	unpaid = owed("Purchase Invoice", "supplier", names)
	return {
		row.name: [
			*bill(unpaid.get(row.name), _("{0} belum dibayar")),
			line([row.supplier_name if row.supplier_name != row.name else None, row.get("custom_otobitz_supplier_no"), row.supplier_group, row.mobile_no]),
		]
		for row in read("Supplier", names, ["name", "supplier_name", "custom_otobitz_supplier_no", "supplier_group", "mobile_no"])
	}


def bill(owes, words):
	return [words.format(owes.count), money(owes.amount)] if owes else ["", ""]


def employees(names, reference_doctype=None):
	return {
		row.name: ["", "", line([row.designation, row.branch, _(row.status) if row.status != "Active" else None])]
		for row in read("Employee", names, ["name", "designation", "branch", "status"])
	}


def items(names, reference_doctype=None):
	"""An item's stock (of every warehouse the user may see) and its price: the buying one on a document that buys, else the selling one."""
	buying = (reference_doctype or "").startswith(("Purchase", "Supplier Quotation", "Request for Quotation", "Material Request"))
	stock, prices = None, {}
	if frappe.has_permission("Bin", "read"):
		stock = dict(frappe.get_list("Bin", filters={"item_code": ["in", names]}, fields=["item_code", {"SUM": "actual_qty", "as": "qty"}], group_by="item_code", order_by=None, limit_page_length=0, as_list=True))
	price_list = frappe.db.get_single_value("Buying Settings", "buying_price_list") if buying else frappe.db.get_single_value("Selling Settings", "selling_price_list")
	if price_list and frappe.has_permission("Item Price", "read"):
		for row in frappe.get_list("Item Price", filters={"item_code": ["in", names], "price_list": price_list}, fields=["item_code", "price_list_rate", "currency"], order_by="valid_from asc, creation asc", limit_page_length=0):
			prices[row.item_code] = money(row.price_list_rate, row.currency)
	return {
		row.name: [
			_("Stok {0}").format(f"{flt(stock.get(row.name), 2):g}") if row.is_stock_item and stock is not None else "",
			prices.get(row.name, ""),
			line([row.item_name if row.item_name != row.name else None, row.item_group]),
		]
		for row in read("Item", names, ["name", "item_name", "item_group", "is_stock_item"])
	}


MASTERS = {"Customer": customers, "Supplier": suppliers, "Employee": employees, "Item": items}
