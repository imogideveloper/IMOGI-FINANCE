# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, add_months, cint, flt, get_first_day, getdate

from imogi_finance import approval, budget_control, tax_invoice_check


class ExpenseRequest(Document):
	"""A request to pay a supplier for expenses: approved by the approvers of its cost center (Approval
	Setting), then billed through a Purchase Invoice made from it and paid like any purchase invoice.

	Status: Draft -> Pending Approval (level by level) -> Approved -> Invoiced (Purchase Invoice submitted) ->
	Paid (the invoice paid in full); Rejected by an approver (cancel and amend to ask again); Cancelled."""

	def validate(self):
		# a PPh chosen with no line ticked: every line withheld; none chosen: no line
		if not self.tax_withholding_category:
			for row in self.items:
				row.apply_pph = 0
		elif not any(row.apply_pph for row in self.items):
			for row in self.items:
				row.apply_pph = 1
		for row in self.items:
			if flt(row.amount) <= 0:
				frappe.throw(_("Row {0}: the amount must be above zero.").format(row.idx))
			if flt(row.discount_amount) < 0 or flt(row.discount_amount) > flt(row.amount):
				frappe.throw(_("Row {0}: the discount must be between zero and the amount.").format(row.idx))
			row.net_amount = flt(flt(row.amount) - flt(row.discount_amount), row.precision("net_amount"))
			# the PPh base is the net amount unless another one is given
			row.pph_base = (flt(row.pph_base) or row.net_amount) if row.apply_pph else 0
			if not row.cost_center:
				frappe.throw(_("Row {0}: choose the cost center.").format(row.idx), frappe.MandatoryError)
			if frappe.db.get_value("Cost Center", row.cost_center, "is_group"):
				frappe.throw(_("Row {0}: {1} is a group: choose one of its cost centers.").format(row.idx, frappe.bold(row.cost_center)))
		# the approvers' cost center: the one all the lines are under (one line's own, the branch of two divisions,
		# the company of two branches)
		self.cost_center = approval.common_cost_center(row.cost_center for row in self.items)
		self.validate_accounts()
		self.set_deferral()
		# the tax invoice's figures first: its PPN gives the PPN Rounding of the totals
		if self.ppn_template:
			tax_invoice_check.take_from_upload(self)
		self.set_totals()
		tax_invoice_check.validate(self)
		if self.docstatus == 0:
			self.status = "Draft"

	def validate_accounts(self):
		for row in self.items:
			company, is_group = frappe.get_cached_value("Account", row.expense_account, ["company", "is_group"])
			if company != self.company:
				frappe.throw(_("Row {0}: account {1} is not of {2}.").format(row.idx, row.expense_account, self.company))
			if is_group:
				frappe.throw(_("Row {0}: account {1} is a group.").format(row.idx, row.expense_account))

	def set_deferral(self):
		"""Its deferred lines (paid now, expensed over months): each its prepaid account from Deferred Expense
		Settings; the start and months of its Deferred Expense section (the first of the request's month and the first line's
		account's default when not given) on each, with its end."""
		from imogi_finance.imogi_finance.doctype.deferred_expense_settings.deferred_expense_settings import deferrable

		deferred = [row for row in self.items if row.is_deferred]
		for row in self.items:
			if not row.is_deferred:
				row.prepaid_account = row.deferred_start_date = row.deferred_end_date = None
				row.deferred_periods = 0
		if not deferred:
			self.deferred_start_date, self.deferred_periods = None, 0
			return
		for row in deferred:
			deferral = deferrable(row.expense_account)
			if not deferral:
				frappe.throw(
					_("Row {0}: {1} cannot be deferred: add it to Deferred Expense Settings (with its prepaid account) or untick Deferred.").format(
						row.idx, frappe.bold(row.expense_account)
					),
					title=_("Not Deferrable"),
				)
			row.prepaid_account = deferral.prepaid_account
			if not cint(self.deferred_periods):
				self.deferred_periods = deferral.default_periods
		self.deferred_start_date = self.deferred_start_date or get_first_day(self.request_date)
		end = add_days(add_months(getdate(self.deferred_start_date), cint(self.deferred_periods)), -1)
		for row in deferred:
			row.deferred_start_date, row.deferred_periods, row.deferred_end_date = self.deferred_start_date, self.deferred_periods, end

	def set_totals(self):
		rates = get_tax_rates(self.ppn_template, self.tax_withholding_category, self.request_date)
		self.ppn_rate, self.pph_rate = rates["ppn_rate"], rates["pph_rate"]
		precision = self.precision("total")
		self.total = flt(sum(flt(row.net_amount) for row in self.items), precision)
		self.pph_base = flt(sum(flt(row.pph_base) for row in self.items if row.apply_pph), precision)
		if not self.tax_withholding_category and self.pph_base:
			frappe.throw(_("Choose the PPh Category (Tax tab) for the lines with Apply PPh."))
		self.total_ppn = flt(self.total * flt(self.ppn_rate) / 100, precision)
		self.ppn_rounding = ppn_rounding(self.ppn_template and self.tax_invoice and self.fp_ppn, self.total_ppn, precision)
		self.total_pph = flt(self.pph_base * flt(self.pph_rate) / 100, precision) if self.tax_withholding_category else 0
		self.grand_total = flt(self.total + self.total_ppn + flt(self.ppn_rounding) - self.total_pph, precision)

	def before_submit(self):
		tax_invoice_check.before_submit(self)
		# within the lines' budgets (ERPNext's Budget: Stop refuses, Warn tells), before anyone is asked
		budget_control.check(self)
		approval.start(self, [row.expense_account for row in self.items], flt(self.grand_total))

	def before_cancel(self):
		invoice = frappe.db.get_value(
			"Purchase Invoice", {"expense_request": self.name, "docstatus": 1}, "name"
		)
		if invoice:
			frappe.throw(
				_("Cancel Purchase Invoice {0} first.").format(frappe.bold(invoice)), title=_("Invoice Exists")
			)

	def on_cancel(self):
		approval.close_all(self)
		self.db_set("status", "Cancelled")

	@frappe.whitelist()
	def approve(self):
		approval.approve(self)

	@frappe.whitelist()
	def reject(self, reason: str):
		approval.reject(self, reason)


def ppn_rounding(tax_invoice_ppn, ppn, precision=2):
	"""The tax invoice's PPN less the rate's: a PPN Rounding line, so the PPN booked is the tax invoice's; within
	Max PPN Rounding (Tax Invoice OCR Settings) when set (0: any difference); none without a tax invoice."""
	if not tax_invoice_ppn:
		return 0
	difference = flt(flt(tax_invoice_ppn) - flt(ppn), precision)
	cap = flt(frappe.get_cached_doc("Tax Invoice OCR Settings").max_ppn_rounding)
	return difference if difference and (not cap or abs(difference) <= cap) else 0


@frappe.whitelist()
def get_tax_rates(ppn_template: str | None = None, tax_withholding_category: str | None = None, date=None,
                  company: str | None = None, expense_request: str | None = None) -> dict:
	"""PPN rate of a purchase tax template (its rows on the net total that add) and the PPh rate of a tax
	withholding category on the date.

	With the account the PPh is withheld to and how it is rounded, so a Purchase Invoice can show the
	withholding before it is saved (purchase_invoice.js): ERPNext computes it on the server during validate
	and offers no preview, so until Save the form shows "PPh 0" and a Grand Total too high by the whole
	withholding. With an Expense Request, its own base and amount come back too -- that request is what the
	server will write onto the invoice (set_pph_base), so the preview says the same thing it will."""
	ppn_rate = 0
	if ppn_template:
		for row in frappe.get_all(
			"Purchase Taxes and Charges",
			filters={"parent": ppn_template, "parenttype": "Purchase Taxes and Charges Template"},
			fields=["charge_type", "rate", "add_deduct_tax"],
		):
			if row.charge_type == "On Net Total" and row.add_deduct_tax != "Deduct":
				ppn_rate += flt(row.rate)
	pph_rate = 0
	if tax_withholding_category:
		date = getdate(date)
		for row in frappe.get_all(
			"Tax Withholding Rate",
			filters={"parent": tax_withholding_category, "parenttype": "Tax Withholding Category"},
			fields=["tax_withholding_rate", "from_date", "to_date"],
			order_by="from_date desc",
		):
			if (not row.from_date or getdate(row.from_date) <= date) and (not row.to_date or date <= getdate(row.to_date)):
				pph_rate = flt(row.tax_withholding_rate)
				break
	pph_account = None
	pph_round_off = 0
	if tax_withholding_category:
		pph_round_off = cint(frappe.db.get_value("Tax Withholding Category", tax_withholding_category, "round_off_tax_amount"))
		pph_account = frappe.db.get_value(
			"Tax Withholding Account",
			{
				"parent": tax_withholding_category,
				"parenttype": "Tax Withholding Category",
				"company": company or frappe.defaults.get_user_default("Company"),
			},
			"account",
		)

	request_pph = None
	if expense_request:
		base, amount = frappe.db.get_value("Expense Request", expense_request, ["pph_base", "total_pph"]) or (None, None)
		request_pph = {"base": flt(base), "amount": flt(amount)}

	return {
		"ppn_rate": ppn_rate,
		"pph_rate": pph_rate,
		"pph_account": pph_account,
		"pph_round_off": pph_round_off,
		"request_pph": request_pph,
		"max_ppn_rounding": flt(frappe.get_cached_doc("Tax Invoice OCR Settings").max_ppn_rounding),
	}


@frappe.whitelist()
def make_purchase_invoice(source_name: str):
	"""A draft Purchase Invoice of an approved Expense Request: one line per expense line (with its account,
	cost center and PPh), its PPN template, the supplier's invoice number and date."""
	request = frappe.get_doc("Expense Request", source_name)
	request.check_permission("read")
	if request.docstatus != 1 or request.status != "Approved":
		frappe.throw(_("Only an approved Expense Request can be invoiced."))
	existing = frappe.db.get_value("Purchase Invoice", {"expense_request": request.name, "docstatus": ["<", 2]}, "name")
	if existing:
		frappe.throw(_("Purchase Invoice {0} is made from it already.").format(frappe.bold(existing)))

	invoice = frappe.new_doc("Purchase Invoice")
	invoice.company = request.company
	invoice.supplier = request.supplier
	invoice.posting_date = frappe.utils.today()
	# its date editable on the invoice, as the request's (ERPNext locks it unless Edit Posting Date is ticked)
	invoice.set_posting_time = 1
	invoice.bill_no = request.supplier_invoice_no
	invoice.bill_date = request.supplier_invoice_date
	# the invoice's own cost center when its lines share one (not a group): each line has its own anyway
	invoice.cost_center = request.cost_center if not frappe.db.get_value("Cost Center", request.cost_center, "is_group") else None
	invoice.expense_request = request.name
	invoice.pph_category = request.tax_withholding_category
	# its deferred lines' schedule (each line's service dates set from it, deferred_expense.set_prepaid_accounts)
	invoice.deferred_start_date = request.get("deferred_start_date")
	invoice.deferred_periods = request.get("deferred_periods")
	tax_invoice_check.copy(request, invoice)
	invoice.apply_tds = 1 if request.pph_base and request.tax_withholding_category else 0
	# an expense line has no item: the default unit (Stock Settings), the invoice's lines need one
	uom = frappe.db.get_single_value("Stock Settings", "stock_uom") or "Nos"
	for row in request.items:
		invoice.append(
			"items",
			{
				"item_name": (row.description or row.expense_account)[:140],
				# the line's description only (empty as on the request; the Expense Account is its own column)
				"description": row.description or "",
				"qty": 1,
				"uom": uom,
				"stock_uom": uom,
				"conversion_factor": 1,
				"stock_qty": 1,
				"rate": row.net_amount,
				"expense_account": row.expense_account,
				"cost_center": row.cost_center,
				"project": row.project,
				"apply_tds": 1 if row.apply_pph and request.tax_withholding_category else 0,
				"tax_withholding_category": request.tax_withholding_category if row.apply_pph else None,
				# a deferred line: booked to its prepaid account, expensed month by month (ERPNext's Process Deferred
				# Accounting) from its start to its end
				"enable_deferred_expense": 1 if row.is_deferred else 0,
				"deferred_expense_account": row.prepaid_account if row.is_deferred else None,
				"service_start_date": row.deferred_start_date if row.is_deferred else None,
				"service_end_date": row.deferred_end_date if row.is_deferred else None,
			},
		)
	invoice.set_missing_values()
	# the request's Supplier NPWP (the supplier's own may be empty; kept, see the tax_id property setter)
	invoice.tax_id = request.supplier_tax_id or invoice.get("tax_id")
	# the request's PPN only (not the company's default purchase taxes)
	invoice.taxes_and_charges = request.ppn_template
	invoice.set("taxes", [])
	if request.ppn_template:
		invoice.append_taxes_from_master()
	# the tax invoice's PPN on the PPN row, with its rounding (as on save: tax_invoice_check.apply_ppn_rounding)
	tax_invoice_check.apply_ppn_rounding(invoice)
	invoice.flags.dont_auto_add_taxes = True
	return invoice


def clear_withholding_rows(invoice, method=None):
	"""Drop the PPh tax row before ERPNext works it out again.

	The Purchase Invoice form draws the withholding row itself so the amount and the Grand Total are right before the
	invoice is saved (purchase_invoice.js). That row is a preview and must never be the one that is kept: ERPNext's
	engine owns it, and it only ever *updates* a row it finds (`update_tax_rows`) -- so where the engine computes
	nothing, a preview row survives with an amount behind which there is no withholding entry and no ledger entry.
	The invoice then saves happily and refuses to submit: "Debit and Credit not equal ... Difference is <the PPh>".

	That is not hypothetical: a category whose rate begins on 2 November, on an invoice dated 31 October, yields no
	rate and so no withholding -- while the Expense Request, which keeps the rate it was made with, still showed one.

	Clearing them here costs nothing, because the engine rebuilds what it is owed a few lines later in the same save.
	"""
	if invoice.docstatus != 0:
		return
	rows = [row for row in (invoice.get("taxes") or []) if not row.get("is_tax_withholding_account")]
	if len(rows) != len(invoice.get("taxes") or []):
		invoice.set("taxes", rows)


def apply_pph_category(invoice, method=None):
	"""Purchase Invoice (draft) not made from an Expense Request: its PPh (pph_category) on every line, or none
	(an Expense Request's lines have theirs, some without: left as they are)."""
	if invoice.docstatus != 0:
		return

	if invoice.get("expense_request"):
		# The lines keep what the request decided -- but the switch above them has to be put back. ERPNext's own
		# form script sets `apply_tds` on a new invoice from the **supplier's** default category
		# (purchase_invoice.js: `frm.doc.apply_tds = frm.doc.__onload.apply_tds ? 1 : 0`), and a supplier without
		# one turns it off, undoing what make_purchase_invoice set. Its withholding engine then stops at its first
		# line -- `if not self.doc.apply_tds: return` -- and nothing is withheld at all, however many lines carry
		# a category. So the document says what its lines say.
		invoice.apply_tds = (
			1 if any(row.get("apply_tds") and row.get("tax_withholding_category") for row in invoice.items) else 0
		)
		return

	category = invoice.get("pph_category")
	invoice.apply_tds = 1 if category else 0
	for row in invoice.items:
		row.apply_tds = 1 if category else 0
		row.tax_withholding_category = category


def set_ppn_summary(invoice, method=None):
	"""Purchase Invoice totals as the Expense Request's: the PPN at the rate (the taxes added less the PPN Rounding,
	which the PPN row holds: tax_invoice_check.apply_ppn_rounding) and the PPh shown, from the lines when not
	chosen."""
	invoice.ppn_amount = flt(invoice.taxes_and_charges_added) - flt(invoice.ppn_rounding)
	if not invoice.get("pph_category"):
		invoice.pph_category = next(
			(row.tax_withholding_category for row in invoice.items if row.get("apply_tds") and row.get("tax_withholding_category")), None
		)


def set_pph_base(invoice, method=None):
	"""Purchase Invoice (draft) of an Expense Request whose PPh base is not the net amount of its lines with
	Apply PPh: ERPNext withholds on those lines, so the withholding entry is given (overridden) with the
	request's base, rate and amount. The entry links to the invoice itself, hence set here (it has its name)."""
	if not invoice.get("expense_request") or invoice.docstatus != 0 or not invoice.apply_tds:
		return
	request = frappe.get_cached_doc("Expense Request", invoice.expense_request)
	pph_on_net = sum(flt(row.net_amount) for row in request.items if row.apply_pph)
	if not request.tax_withholding_category or flt(request.pph_base) == flt(pph_on_net):
		return
	invoice.override_tax_withholding_entries = 1
	invoice.set(
		"tax_withholding_entries",
		[
			{
				"tax_withholding_category": request.tax_withholding_category,
				"party_type": "Supplier",
				"party": invoice.supplier,
				"tax_rate": request.pph_rate,
				"taxable_amount": request.pph_base,
				"withholding_amount": request.total_pph,
				"taxable_doctype": "Purchase Invoice",
				"taxable_name": invoice.name,
				"withholding_doctype": "Purchase Invoice",
				"withholding_name": invoice.name,
				"company": invoice.company,
			}
		],
	)


def update_from_invoice(invoice, method=None):
	"""Purchase Invoice submitted / cancelled / paid: the status of its Expense Request (Invoiced, Paid, or back
	to Approved)."""
	if not invoice.get("expense_request"):
		return
	request = frappe.get_doc("Expense Request", invoice.expense_request)
	if request.docstatus != 1 or request.status not in ("Approved", "Invoiced", "Paid"):
		return
	if invoice.docstatus == 1:
		paid = flt(frappe.db.get_value("Purchase Invoice", invoice.name, "outstanding_amount")) <= 0
		request.db_set({"purchase_invoice": invoice.name, "status": "Paid" if paid else "Invoiced"})
	else:
		request.db_set({"purchase_invoice": None, "status": "Approved"})
	request.notify_update()


def set_payment_expense_request(payment, method=None):
	"""Payment Entry: the Expense Request of the (first) purchase invoice it pays, for the request's Connections."""
	invoices = [ref.reference_name for ref in payment.get("references") or [] if ref.reference_doctype == "Purchase Invoice"]
	payment.expense_request = next(
		(request for request in (frappe.db.get_value("Purchase Invoice", name, "expense_request") for name in invoices) if request),
		None,
	)


def purchase_invoice_dashboard(data):
	"""Purchase Invoice > Connections: what it was made from (an Expense Request, or a Purchase Order and its
	Purchase Receipt) and its payments, nothing else."""
	data["internal_links"] = {
		"Expense Request": "expense_request",
		"Purchase Order": ["items", "purchase_order"],
		"Purchase Receipt": ["items", "purchase_receipt"],
	}
	data["transactions"] = [
		{"label": _("Made From"), "items": ["Expense Request", "Purchase Order", "Purchase Receipt"]},
		{"label": _("Payment"), "items": ["Payment Entry"]},
	]
	return data


def update_from_payment(payment, method=None):
	"""Payment Entry submitted / cancelled: the Expense Requests of the purchase invoices it pays become Paid (or
	back to Invoiced)."""
	for ref in payment.get("references") or []:
		if ref.reference_doctype != "Purchase Invoice":
			continue
		invoice = frappe.get_doc("Purchase Invoice", ref.reference_name)
		if invoice.get("expense_request") and invoice.docstatus == 1:
			update_from_invoice(invoice)
