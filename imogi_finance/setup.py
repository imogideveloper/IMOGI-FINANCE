"""Setup run after install and on every migrate: what the app needs outside its own doctypes."""

import json

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from imogi_finance import bom_edit

from imogi_finance.approval import APPROVER_ROLE
from imogi_finance.receipt import ensure_branding_rows, ensure_receipt_print_format

# a Faktur Pajak Keluaran's transaction code (CoreTax's Kode Transaksi, as Tax Profile's options)
CORETAX_TRX_CODES = "\n" + "\n".join(
	[
		"01 - kepada selain Pemungut PPN",
		"02 - kepada Pemungut PPN Instansi Pemerintah",
		"03 - kepada Pemungut PPN selain Instansi Pemerintah",
		"04 - DPP Nilai Lain",
		"05 - Besaran tertentu",
		"06 - kepada orang pribadi pemegang paspor luar negeri",
		"07 - fasilitas PPN tidak dipungut / ditanggung pemerintah",
		"08 - fasilitas dibebaskan PPN",
		"09 - penyerahan aktiva (16D UU PPN)",
		"10 - Penyerahan lainnya",
	]
)

def party_bank_fields():
	"""A supplier's / customer's bank account, at the top of its Accounting tab (as an employee's on its form)."""
	return [
		{"fieldname": "bank_details_section", "label": "Bank Details", "fieldtype": "Section Break", "insert_after": "accounting_tab"},
		{"fieldname": "bank", "label": "Bank", "fieldtype": "Link", "options": "Bank", "insert_after": "bank_details_section"},
		{"fieldname": "bank_account_no", "label": "Bank Account No", "fieldtype": "Data", "insert_after": "bank"},
		{"fieldname": "bank_details_column", "fieldtype": "Column Break", "insert_after": "bank_account_no"},
		{"fieldname": "bank_account_holder", "label": "Account Holder", "fieldtype": "Data", "insert_after": "bank_details_column"},
		{"fieldname": "bank_branch", "label": "Branch", "fieldtype": "Data", "insert_after": "bank_account_holder"},
	]


CUSTOM_FIELDS = {
	# POS: which named discount the cashier picked (pos_discount.py). A POS Invoice posts no ledger
	# entry and consolidation flattens the discount into the item rate, so after that this field is
	# the only record of which account the potongan belongs to.
	"POS Invoice": [
		{
			"fieldname": "imf_discount_type",
			"label": "Jenis Diskon",
			"fieldtype": "Link",
			"options": "IMOGI POS Discount",
			"insert_after": "additional_discount_percentage",
			"read_only": 1,
			"no_copy": 1,
			"print_hide": 1,
			"depends_on": "imf_discount_type",
		},
	],
	# the Journal Entry that reclassed this consolidated invoice's discounts out of revenue
	"Sales Invoice": [
		{
			"fieldname": "imf_discount_journal",
			"label": "Discount Journal Entry",
			"fieldtype": "Link",
			"options": "Journal Entry",
			"insert_after": "additional_discount_percentage",
			"hidden": 1,
			"read_only": 1,
			"no_copy": 1,
			"print_hide": 1,
		},
	],
	"Purchase Invoice": [
		{
			"fieldname": "expense_request",
			"label": "Expense Request",
			"fieldtype": "Link",
			"options": "Expense Request",
			"insert_after": "supplier_name",
			"read_only": 1,
			"no_copy": 1,
			"depends_on": "expense_request",
			"in_standard_filter": 1,
			"search_index": 1,
		},
		# the journal reversing the accruals its lines settle, posted with it (accrual.clear)
		{"fieldname": "accrual_journal", "label": "Accrual Reversal", "fieldtype": "Link", "options": "Journal Entry",
			"insert_after": "expense_request", "read_only": 1, "no_copy": 1, "depends_on": "accrual_journal"},
		# the Taxes section as the Expense Request's: PPh (applied to every line, see apply_pph_category) and the
		# tax invoice's check beside it; the totals' PPN at the rate and its rounding (the tax invoice's less it),
		# set on save (set_ppn_summary)
		{"fieldname": "pph_category", "label": "PPh", "fieldtype": "Link", "options": "Tax Withholding Category",
			"insert_after": "column_break_58"},
		{"fieldname": "tax_invoice_badge", "label": "Tax Invoice Check", "fieldtype": "HTML", "insert_after": "pph_category"},
		{"fieldname": "ppn_amount", "label": "PPN", "fieldtype": "Currency", "options": "currency", "read_only": 1,
			"no_copy": 1, "insert_after": "taxes_and_charges_added"},
		{"fieldname": "ppn_rounding", "label": "PPN Rounding", "fieldtype": "Currency", "options": "currency", "read_only": 1,
			"no_copy": 1, "depends_on": "eval:doc.ppn_rounding", "insert_after": "taxes_and_charges_deducted"},
		# its deferred lines' schedule (Deferred Expense: each line's service start and end from it), shown once a
		# line is deferred, after the totals
		{"fieldname": "deferred_section", "label": "Deferred Expense", "fieldtype": "Section Break", "insert_after": "outstanding_amount",
			"depends_on": "eval:(doc.items || []).some((row) => row.enable_deferred_expense)"},
		{"fieldname": "deferred_start_date", "label": "Start Date", "fieldtype": "Date", "insert_after": "deferred_section", "description": ""},
		{"fieldname": "deferred_periods", "label": "Months", "fieldtype": "Int", "non_negative": 1, "insert_after": "deferred_start_date", "description": ""},
		{"fieldname": "deferred_column", "fieldtype": "Column Break", "insert_after": "deferred_periods"},
		{"fieldname": "deferred_summary", "label": "Schedule", "fieldtype": "HTML", "insert_after": "deferred_column"},
		# its schedule, month by month (deferred_expense.js), a tab after Details shown once a line is deferred
		{"fieldname": "deferred_tab", "label": "Deferred", "fieldtype": "Tab Break", "insert_after": "supplied_items",
			"depends_on": "eval:(doc.items || []).some((row) => row.enable_deferred_expense)"},
		{"fieldname": "deferred_schedule", "label": "Deferred Schedule", "fieldtype": "HTML", "insert_after": "deferred_tab"},
	],
	# the purchase request (Auto Trust's used-car RFQ, with its own taxes): its tax invoice as the Expense
	# Request's, chosen in its Taxes section (tax_invoice, see tax_invoice_fields) with the check under it; the
	# vendor's NPWP and the PPN of its taxes to check the tax invoice against (tax_invoice_check.DOCUMENTS)
	"Request for Quotation": [
		{"fieldname": "vendor_tax_id", "label": "Vendor NPWP", "fieldtype": "Data", "read_only": 1, "hidden": 1,
			"fetch_from": "purchase_vendor.tax_id", "insert_after": "purchase_vendor"},
		{"fieldname": "tax_invoice_badge", "label": "Tax Invoice Check", "fieldtype": "HTML", "insert_after": "taxes_and_charges"},
		{"fieldname": "ppn_amount", "label": "PPN", "fieldtype": "Currency", "options": "currency", "read_only": 1,
			"hidden": 1, "no_copy": 1, "insert_after": "total_taxes_and_charges"},
		# the tax invoice's PPN less the rate's (as the Expense Request's), in the Grand Total
		{"fieldname": "ppn_rounding", "label": "PPN Rounding", "fieldtype": "Currency", "options": "currency", "read_only": 1,
			"no_copy": 1, "depends_on": "eval:doc.ppn_rounding", "insert_after": "ppn_amount"},
	],
	# the Administrative Payment Voucher a Journal Entry was posted from (its Connections tab)
	"Journal Entry": [
		{"fieldname": "administrative_payment_voucher", "label": "Payment Voucher", "fieldtype": "Link",
			"options": "Administrative Payment Voucher", "read_only": 1, "no_copy": 1, "search_index": 1, "insert_after": "user_remark"},
		# a month of a payment voucher's deferred line expensed (deferred_expense.book_voucher_months)
		{"fieldname": "deferred_voucher", "label": "Deferred From", "fieldtype": "Link", "options": "Administrative Payment Voucher",
			"read_only": 1, "no_copy": 1, "search_index": 1, "insert_after": "administrative_payment_voucher", "depends_on": "deferred_voucher"},
		# the accrual it recognised (accrual.make_journal)
		{"fieldname": "accrual_register", "label": "Accrual Register", "fieldtype": "Link", "options": "Accrual Register",
			"read_only": 1, "no_copy": 1, "search_index": 1, "insert_after": "deferred_voucher", "depends_on": "accrual_register"},
		# the money of an unknown sender it books (customer_guarantee.make_journal)
		{"fieldname": "cg_register", "label": "CG Register", "fieldtype": "Link", "options": "CG Register",
			"read_only": 1, "no_copy": 1, "search_index": 1, "insert_after": "accrual_register", "depends_on": "cg_register"},
		# ... and that gives it where it belongs (cg_special.make_journal)
		{"fieldname": "cg_clearing", "label": "CG Clearing", "fieldtype": "Link", "options": "CG Clearing",
			"read_only": 1, "no_copy": 1, "search_index": 1, "insert_after": "cg_register", "depends_on": "cg_clearing"},
	],
	# a line billing what was accrued: the accrual it settles (accrual.py), as an Expense Request's line
	"Purchase Invoice Item": [
		{"fieldname": "accrual_section", "fieldtype": "Section Break", "label": "Accrual", "insert_after": "service_end_date"},
		{"fieldname": "is_accrual", "fieldtype": "Check", "label": "Accrual", "description": "This expense was accrued already: its bill settles the accrual", "no_copy": 1, "insert_after": "accrual_section"},
		{"fieldname": "accrual_type", "fieldtype": "Link", "label": "Accrual Type", "options": "Accrual Type", "depends_on": "is_accrual", "mandatory_depends_on": "is_accrual", "no_copy": 1, "insert_after": "is_accrual"},
		{"fieldname": "service_reference", "fieldtype": "Data", "label": "Service Reference", "depends_on": "is_accrual", "no_copy": 1, "insert_after": "accrual_type"},
		{"fieldname": "service_period", "fieldtype": "Date", "label": "Service Period", "depends_on": "is_accrual", "mandatory_depends_on": "", "description": "The month the service was used", "no_copy": 1, "insert_after": "service_reference"},
		{"fieldname": "realization", "fieldtype": "Select", "label": "Realization", "options": "\nFinal\nPartial", "depends_on": "is_accrual", "no_copy": 1, "insert_after": "service_period"},
		{"fieldname": "accrual_matching", "fieldtype": "Select", "label": "Matching Status", "options": "\nMatched\nReview Required\nReleased", "depends_on": "is_accrual", "read_only": 1, "no_copy": 1, "insert_after": "realization"},
		{"fieldname": "accrual_note", "fieldtype": "Data", "label": "Note", "length": 240, "depends_on": "eval:doc.is_accrual && doc.accrual_note", "read_only": 1, "no_copy": 1, "insert_after": "accrual_matching"},
		{"fieldname": "accrual_column", "fieldtype": "Column Break", "insert_after": "accrual_note"},
		{"fieldname": "accrual_register", "fieldtype": "Link", "label": "Accrual Reference", "options": "Accrual Register", "depends_on": "is_accrual", "no_copy": 1, "insert_after": "accrual_column"},
		{"fieldname": "accrual_outstanding", "fieldtype": "Currency", "label": "Outstanding Accrual", "options": "Company:company:default_currency", "depends_on": "is_accrual", "read_only": 1, "no_copy": 1, "insert_after": "accrual_register"},
		{"fieldname": "accrual_amount", "fieldtype": "Currency", "label": "Accrual Allocation", "options": "Company:company:default_currency", "depends_on": "is_accrual", "read_only_depends_on": "eval:doc.realization != 'Partial'", "no_copy": 1, "insert_after": "accrual_outstanding"},
		{"fieldname": "accrual_variance", "fieldtype": "Currency", "label": "Variance", "options": "Company:company:default_currency", "depends_on": "is_accrual", "read_only": 1, "no_copy": 1, "insert_after": "accrual_amount"},
		{"fieldname": "accrual_matched_by", "fieldtype": "Select", "label": "Matched", "options": "\nAutomatic\nManual", "hidden": 1, "read_only": 1, "no_copy": 1, "insert_after": "accrual_variance"},
		{"fieldname": "accrual_skipped", "fieldtype": "Check", "label": "Not an Accrual", "hidden": 1, "read_only": 1, "no_copy": 1, "insert_after": "accrual_matched_by"},
		{"fieldname": "expense_request_item", "fieldtype": "Data", "label": "Expense Request Line", "hidden": 1, "read_only": 1, "no_copy": 1, "search_index": 1, "insert_after": "accrual_matched_by"},
	],
	"Journal Entry Account": [
		{"fieldname": "deferred_row", "label": "Deferred Line", "fieldtype": "Data", "read_only": 1, "hidden": 1, "no_copy": 1,
			"search_index": 1, "insert_after": "user_remark"},
	],
	# Budget (ERPNext's) as Budget Control shows it (public/js/budget.js): its control actions as one table
	"Budget": [
		{"fieldname": "control_matrix", "label": "Control Action", "fieldtype": "HTML", "insert_after": "section_break_16"},
		# the Budget Plan that made it (kept by its revisions: they copy it), said in the form's headline
		{"fieldname": "budget_plan", "label": "Budget Plan", "fieldtype": "Link", "options": "Budget Plan", "read_only": 1,
			"hidden": 1, "insert_after": "revision_of", "search_index": 1},
	],
	# a sales tax template's Faktur Pajak transaction code (CoreTax XML): an invoice with it takes it
	"Sales Taxes and Charges Template": [
		{"fieldname": "coretax_trx_code", "label": "CoreTax Transaction Code", "fieldtype": "Select", "options": CORETAX_TRX_CODES,
			"insert_after": "tax_category",
			"description": "The Faktur Pajak's Kode Transaksi of an invoice with this template (blank: the Tax Profile's)"},
	],
	# a bank statement import's period, lines and totals, as its bank's file states them (bank_statement.py): its list
	# by them (not by the file's name); on the form its preview shows them
	# a bank transaction's fees side by side, as its deposit and withdrawal
	"Bank Transaction": [
		{"fieldname": "imf_fee_column_break", "fieldtype": "Column Break", "insert_after": "included_fee"},
	],
	# a customer's payment through their Customer Receipt (customer_receipt.py), and its branch; the Expense
	# Request of the purchase invoice it pays (set on save): its payments on the Expense Request's Connections tab
	"Payment Entry": [
		{"fieldname": "expense_request", "label": "Expense Request", "fieldtype": "Link", "options": "Expense Request",
			"read_only": 1, "hidden": 1, "no_copy": 1, "search_index": 1, "insert_after": "party_name"},
		{"fieldname": "customer_receipt", "label": "Customer Receipt", "fieldtype": "Link", "options": "Customer Receipt",
			"insert_after": "expense_request", "depends_on": "eval:doc.payment_type == 'Receive' && doc.party_type == 'Customer'",
			"no_copy": 1, "allow_on_submit": 0, "in_standard_filter": 1},
		{"fieldname": "branch", "label": "Branch", "fieldtype": "Link", "options": "Branch", "insert_after": "customer_receipt",
			"read_only": 1, "depends_on": "branch", "in_standard_filter": 1},
		# the Transfer Application it pays a beneficiary of (transfer_application.py)
		{"fieldname": "transfer_application", "label": "Transfer Application", "fieldtype": "Link", "options": "Transfer Application",
			"insert_after": "branch", "read_only": 1, "no_copy": 1, "depends_on": "transfer_application", "in_standard_filter": 1},
		# the money of an unknown sender given its owner (cg_clearing.make_payment)
		{"fieldname": "cg_clearing", "label": "CG Clearing", "fieldtype": "Link", "options": "CG Clearing",
			"insert_after": "transfer_application", "read_only": 1, "no_copy": 1, "search_index": 1, "depends_on": "cg_clearing"},
	],
	"Bank Statement Import": [
		{"fieldname": "statement_from", "label": "Period From", "fieldtype": "Date", "insert_after": "bank",
			"hidden": 1, "read_only": 1, "no_copy": 1},
		{"fieldname": "statement_to", "label": "Period", "fieldtype": "Date", "insert_after": "statement_from",
			"hidden": 1, "read_only": 1, "no_copy": 1, "in_list_view": 1, "in_standard_filter": 1, "search_index": 1},
		{"fieldname": "statement_lines", "label": "Lines", "fieldtype": "Int", "insert_after": "statement_to",
			"hidden": 1, "read_only": 1, "no_copy": 1, "in_list_view": 1},
		{"fieldname": "statement_credit", "label": "Credit", "fieldtype": "Currency", "insert_after": "statement_lines",
			"hidden": 1, "read_only": 1, "no_copy": 1, "in_list_view": 1},
		{"fieldname": "statement_debit", "label": "Debit", "fieldtype": "Currency", "insert_after": "statement_credit",
			"hidden": 1, "read_only": 1, "no_copy": 1, "in_list_view": 1},
		# the balances the bank printed. The closing one is what the Bank Reconciliation Tool is meant to be compared
		# against; kept here so the tool can read it from the database instead of opening the statement file again
		{"fieldname": "statement_opening", "label": "Opening Balance", "fieldtype": "Currency", "insert_after": "statement_debit",
			"hidden": 1, "read_only": 1, "no_copy": 1},
		{"fieldname": "statement_closing", "label": "Closing Balance", "fieldtype": "Currency", "insert_after": "statement_opening",
			"hidden": 1, "read_only": 1, "no_copy": 1},
	],
	# a supplier's account (where we pay it), on the supplier itself: Bank Account holds only the company's own
	"Supplier": [*party_bank_fields()],
	# the buyer of a Faktur Pajak Keluaran (CoreTax XML, coretax.py): its NPWP / NIK is ERPNext's Tax ID; its account
	# (where a refund goes, how its transfers are told apart) on the customer itself, as a supplier's
	"Customer": [
		*party_bank_fields(),
		{"fieldname": "coretax_id_type", "label": "Buyer ID Type", "fieldtype": "Select", "insert_after": "tax_id",
			"options": "\nTIN\nNational ID\nPassport\nOther ID",
			"description": "For the Faktur Pajak (CoreTax): TIN = NPWP (16 digits) in Tax ID, National ID = NIK in Tax ID. Blank: TIN for a company, National ID for an individual"},
		{"fieldname": "coretax_nitku", "label": "NITKU", "fieldtype": "Data", "insert_after": "coretax_id_type", "depends_on": "eval:doc.coretax_id_type!='National ID'",
			"description": "22 digits, the buyer's place of business (blank: its NPWP + 000000, the head office)"},
	],
	# an outlet's POS Profile: which branch it is, and which item codes it is allowed to
	# sell. The catalogue is filtered by the item code's prefix (DS / DSC = Dirnosaurus,
	# PLT = Pecel Lele Tobrut), which pos_variant.get_items applies to the POS grid.
	"Stock Entry": [
		# the sale whose ingredients this entry issued (pos_backflush.py), so cancelling the sale
		# can find its issue and put the ingredients back
		{"fieldname": "imogi_pos_invoice", "label": "POS Invoice", "fieldtype": "Link", "options": "POS Invoice",
			"insert_after": "remarks", "read_only": 1, "no_copy": 1, "search_index": 1},
	],
	"POS Profile": [
		{"fieldname": "imogi_branch", "label": "Branch", "fieldtype": "Link", "options": "Branch",
			"insert_after": "warehouse",
			"description": "Cabang yang memakai POS Profile ini"},
		# inside the stock "Filters" section, under the users table — see set_pos_profile_ui
		# for how the two columns are formed
		{"fieldname": "imogi_prefix_picker", "fieldtype": "HTML", "insert_after": "applicable_for_users"},
		{"fieldname": "imogi_item_prefixes", "label": "Prefix Kode Item", "fieldtype": "Data",
			"insert_after": "imogi_prefix_picker",
			"description": "Dipisah koma, mis. DS,DSC. Kosongkan untuk menampilkan semua produk."},
	],
}


def approval_fields(doctype, before):
	"""The Approval tab of a purchase (Request for Quotation / Purchase Order, see purchase_approval.py), as the
	Expense Request's: its status and its steps (approval_steps.js); the setting, each level's approver and when,
	the rejection kept in hidden fields, which the steps show."""
	common = {"read_only": 1, "no_copy": 1, "allow_on_submit": 1, "print_hide": 1}
	fields = [
		{"fieldname": "approval_tab", "label": "Approval", "fieldtype": "Tab Break"},
		{"fieldname": "approval_section", "fieldtype": "Section Break"},
		{"fieldname": "approval_status", "label": "Approval Status", "fieldtype": "Select",
			"options": "\nPending Approval\nApproved\nRejected", "in_standard_filter": 1, "search_index": 1, **common},
		{"fieldname": "approval_setting", "label": "Approval Setting", "fieldtype": "Link", "options": "Approval Setting", "hidden": 1, **common},
		{"fieldname": "approval_column", "fieldtype": "Column Break"},
		{"fieldname": "current_level", "label": "Waiting For Level", "fieldtype": "Int", "depends_on": "current_level", "hidden": 1, **common},
		{"fieldname": "approval_steps_section", "label": "Steps", "fieldtype": "Section Break"},
		{"fieldname": "approval_steps", "label": "Approval Steps", "fieldtype": "HTML"},
	]
	for level in (1, 2, 3):
		fields += [
			{"fieldname": f"level_{level}_section", "label": f"Level {level}", "fieldtype": "Section Break", "depends_on": f"level_{level}_user", "hidden": 1},
			{"fieldname": f"level_{level}_user", "label": "Approver", "fieldtype": "Link", "options": "User", **common},
			{"fieldname": f"level_{level}_column", "fieldtype": "Column Break"},
			{"fieldname": f"level_{level}_approved_on", "label": "Approved On", "fieldtype": "Datetime", **common},
		]
	fields += [
		{"fieldname": "rejection_section", "label": "Rejection", "fieldtype": "Section Break", "depends_on": "rejected_by", "hidden": 1},
		{"fieldname": "rejected_by", "label": "Rejected By", "fieldtype": "Link", "options": "User", **common},
		{"fieldname": "rejected_on", "label": "Rejected On", "fieldtype": "Datetime", **common},
		{"fieldname": "rejection_column", "fieldtype": "Column Break"},
		{"fieldname": "rejection_reason", "label": "Reason", "fieldtype": "Small Text", **common},
	]
	for field in fields:
		field["insert_after"] = before
		before = field["fieldname"]
	return fields


def tax_invoice_fields(doctype):
	"""A Tax Invoice tab (before Payments) on Purchase / Sales Invoice, the same fields as the Expense Request's
	Tax Invoice section (see tax_invoice_check); editable after submit: the tax invoice often comes later."""
	meta = frappe.get_meta(doctype)
	names = [df.fieldname for df in meta.fields]
	# Checked directly for the literal field this function creates, not via
	# a startswith("tax_invoice", "fp_") guess at whatever field happened to
	# precede the insertion point - that heuristic broke on Request for
	# Quotation, which already carries an unrelated "tax_invoice_badge"
	# field from elsewhere, so "before" landed on it and the subsequent
	# names.index("tax_invoice_tab") raised ValueError since that field was
	# never actually created here.
	if "tax_invoice_tab" in names:  # already there - reinsert at the same spot
		before = names[names.index("tax_invoice_tab") - 1]
	elif "payments_tab" in names:
		before = names[names.index("payments_tab") - 1]
	else:
		before = names[-1]
	common = {"allow_on_submit": 1, "no_copy": 1, "print_hide": 1}
	currency = "Company:company:default_currency"
	fields = [
		{"fieldname": "tax_invoice_tab", "label": "Tax Invoice", "fieldtype": "Tab Break"},
		{"fieldname": "tax_invoice_section", "label": "Tax Invoice (Faktur Pajak)", "fieldtype": "Section Break"},
		{"fieldname": "tax_invoice", "label": "Tax Invoice No", "fieldtype": "Link", "options": "Tax Invoice OCR Upload", **common,
			"hidden": 0, "read_only": 0, "mandatory_depends_on": "",
			"description": "The party's tax invoices uploaded (Tax Invoice OCR Upload), not used yet; or attach its PDF below"},
		{"fieldname": "tax_invoice_file", "label": "Tax Invoice File", "fieldtype": "Attach", **common},
		{"fieldname": "tax_invoice_no", "label": "Tax Invoice Number", "fieldtype": "Data", "search_index": 1, "in_standard_filter": 1,
			"read_only": 1, "hidden": 1, **common},
		{"fieldname": "tax_invoice_date", "label": "Tax Invoice Date", "fieldtype": "Date", "read_only": 1, **common},
		*(
			[
				{"fieldname": "coretax_trx_code", "label": "CoreTax Transaction Code", "fieldtype": "Select", "options": CORETAX_TRX_CODES,
					"allow_on_submit": 1, "print_hide": 1,
					"description": "Its Faktur Pajak's Kode Transaksi (blank: its tax template's, else the Tax Profile's)"},
			]
			if doctype == "Sales Invoice"
			else []
		),
		{"fieldname": "tax_invoice_column", "fieldtype": "Column Break"},
		{"fieldname": "tax_invoice_check", "label": "Check Against the Invoice", "fieldtype": "HTML"},
		{"fieldname": "fp_dpp", "label": "Tax Invoice DPP", "fieldtype": "Currency", "options": currency, "hidden": 1, **common},
		{"fieldname": "fp_harga_jual", "label": "Tax Invoice Harga Jual", "fieldtype": "Currency", "options": currency, "hidden": 1, **common},
		{"fieldname": "fp_ppn", "label": "Tax Invoice PPN", "fieldtype": "Currency", "options": currency, "hidden": 1, **common},
		{"fieldname": "fp_npwp", "label": "Tax Invoice NPWP", "fieldtype": "Data", "hidden": 1, **common},
		{"fieldname": "tax_invoice_status", "label": "Tax Invoice Check", "fieldtype": "Select", "options": "\nMatched\nMismatch",
			"read_only": 1, "in_standard_filter": 1, **common},
	]
	for field in fields:
		field["insert_after"] = before
		before = field["fieldname"]
	return fields


# who may submit past a budget's Stop (warned only): ERPNext's Company Exception Budget Approver Role, set to it
# once (patches.set_budget_override_role)
BUDGET_OVERRIDE_ROLE = "Budget Override"


def after_migrate():
	ensure_role(APPROVER_ROLE, "Approves the expense requests assigned to them (Approval Setting)")
	ensure_role(BUDGET_OVERRIDE_ROLE, "Submits past a budget's Stop, warned only (Company: Exception Budget Approver Role)")
	ensure_payment_voucher_reasons()
	ensure_budget_request_reasons()
	ensure_expense_descriptions()
	ensure_display_names()
	add_budget_sidebar_links()
	add_tax_sidebar_links()
	add_selling_sidebar_links()
	set_budget_ui()
	set_deferred_ui()
	create_custom_fields(CUSTOM_FIELDS, update=True)
	# (after the custom fields: their field orders place some of them)
	set_pos_profile_ui()
	ensure_receipt_print_format()
	ensure_branding_rows()
	set_quick_entry_off()
	set_bank_account_ui()
	set_stock_reconciliation_ui()
	set_bank_statement_import_ui()
	set_bank_reconciliation_ui()
	# a submitted BOM's recipe editable in place, instead of cancel-and-amend
	bom_edit.enable_inline_edit()
	create_custom_fields({doctype: tax_invoice_fields(doctype) for doctype in ("Purchase Invoice", "Sales Invoice", "Request for Quotation")}, update=True)
	# the purchases' approval (their tabs placed by Auto Trust's field order)
	create_custom_fields(
		{"Request for Quotation": approval_fields("Request for Quotation", "tax_invoice_status"),
			"Purchase Order": [
				# the Request for Quotation a Purchase Order was made from, if any - purchase_approval.start()
				# inherits that RFQ's approval instead of asking for its own when this is set
				# (approved_with()), and tax_invoice_check.purchase_request_of() looks a Purchase Order's
				# tax invoice up by it. Referenced by both since this app's codebase began, but never
				# actually declared as a field anywhere - it only ever existed because some earlier site
				# had it added by hand.
				{
					"fieldname": "request_for_quotation", "label": "Request for Quotation", "fieldtype": "Link",
					"options": "Request for Quotation", "insert_after": "supplier",
					"hidden": 1, "read_only": 1, "no_copy": 1, "print_hide": 1,
				},
				*approval_fields("Purchase Order", "connections_tab"),
			],
			# otobitz_integration's own per-branch cost center (Purchase Order already has both -
			# purchase_approval.cost_center_of() now reads custom_cost_center_cabang too, for both):
			# without one, approval had nothing to resolve a Cost Center from at all, reported live
			# as "No Approval Setting ... Cost Center (none)" on a document with no items yet.
			"Supplier Quotation": [
				{
					"fieldname": "custom_otobitz_branch", "label": "Branch", "fieldtype": "Link",
					"options": "Branch", "insert_after": "supplier",
				},
				{
					"fieldname": "custom_cost_center_cabang", "label": "Cost Center Cabang", "fieldtype": "Link",
					"options": "Cost Center", "insert_after": "custom_otobitz_branch",
				},
				*approval_fields("Supplier Quotation", "connections_tab"),
			]},
		update=True,
	)
	# superseded by the approval fields just above (its own real signer, once Approved) - still on
	# some sites from before those existed, otherwise create_custom_fields never removes a field
	# that drops out of its own list
	if frappe.db.exists("Custom Field", "Supplier Quotation-custom_approved_by"):
		frappe.delete_doc("Custom Field", "Supplier Quotation-custom_approved_by", ignore_permissions=True)
	# the Material Issue a Sales Invoice's BOM-based lines were deducted by, if any -
	# pos_bom_stock.py creates it on submit and cancels it on the invoice's own cancel
	create_custom_fields(
		{"Sales Invoice": [
			{
				"fieldname": "custom_bom_stock_entry", "label": "BOM Stock Entry", "fieldtype": "Link",
				"options": "Stock Entry", "insert_after": "set_warehouse",
				"hidden": 1, "read_only": 1, "no_copy": 1, "print_hide": 1,
			},
		]},
		update=True,
	)
	# Not Paid / In Payment / Paid - the 3-state progression Odoo itself ships (payment_state) that plain
	# ERPNext has no equivalent for; kept current by payment_state.py's own hooks + its Bank Reconciliation
	# Tool monkeypatch, not computed here - see that module's own docstring for the full reasoning
	create_custom_fields(
		{doctype: [
			{
				"fieldname": "custom_payment_state", "label": "Payment State", "fieldtype": "Select",
				"options": "\nNot Paid\nIn Payment\nPaid", "insert_after": "status",
				"hidden": 1, "read_only": 1, "no_copy": 1, "print_hide": 1, "in_standard_filter": 1,
			},
		] for doctype in ("Sales Invoice", "Purchase Invoice")},
		update=True,
	)


# the usual reasons of a payment voucher (only made when missing: they are the users' to change)
PAYMENT_VOUCHER_REASONS = [
	("Biaya Admin Bank", "Pay", 0),
	("Setoran Pajak", "Pay", 1),
	("Pengisian Kas Kecil", "Pay", 0),
	("Refund ke Customer", "Pay", 1),
	("Denda", "Pay", 1),
	("Sumbangan", "Pay", 1),
	("Bunga / Jasa Giro", "Receive", 0),
	("Pengembalian Deposit", "Receive", 1),
	("Klaim Asuransi", "Receive", 1),
	("Lain-lain", "", 1),
]


# the reasons a budget request is made (Budget Request Reason), each short enough to read whole as its subject in
# Outstanding Approvals; added once each (insert-only: renamed or disabled by hand, kept so)
BUDGET_REQUEST_REASONS = {
	"Additional Budget Request": [
		"Promosi & pameran",
		"Volume penjualan naik",
		"Harga vendor naik",
		"Kebutuhan tak terduga",
		"Perbaikan mendesak",
		"Penambahan karyawan",
		"Pembukaan cabang baru",
		"Kegiatan customer",
		"Perizinan & regulasi",
		"Budget awal kurang",
	],
	"Budget Reclass Request": [
		"Sisa budget dipindah",
		"Perubahan prioritas",
		"Realokasi antar cabang",
		"Realokasi antar divisi",
		"Koreksi salah alokasi",
		"Pos budget berlebih",
		"Penggabungan kegiatan",
		"Jadwal kegiatan geser",
		"Efisiensi biaya",
		"Pos lain mendesak",
	],
}

# what an Expense Request / Payment Voucher line is for (Expense Description), per document: 24 characters at
# most; added once each kind (insert-only: renamed or disabled by hand, kept so)
EXPENSE_DESCRIPTIONS = {
	"Expense Request": [
		"Operasional harian",
		"BBM & tol kendaraan",
		"Parkir & transportasi",
		"Jasa kuli & angkut",
		"Perbaikan kendaraan",
		"Sewa gedung & kantor",
		"Kegiatan pameran",
		"Kebutuhan kantor",
		"Perjalanan dinas",
		"Jamuan & entertain",
	],
	"Payment Voucher": [
		"Admin bulanan bank",
		"Bunga jasa giro",
		"Setoran PPN",
		"Setoran PPh 23",
		"Setoran PPh 4(2)",
		"Pengisian kas kecil",
		"Sumbangan & donasi",
		"Denda & penalti",
		"Refund customer",
		"Klaim asuransi",
	],
}


def ensure_expense_descriptions():
	if not frappe.db.exists("DocType", "Expense Description"):
		return
	for applies_to, descriptions in EXPENSE_DESCRIPTIONS.items():
		if frappe.db.exists("Expense Description", {"applies_to": applies_to}):
			continue
		for description in descriptions:
			if not frappe.db.exists("Expense Description", description):
				frappe.get_doc({"doctype": "Expense Description", "description": description, "applies_to": applies_to}).insert(ignore_permissions=True)


def ensure_budget_request_reasons():
	if not frappe.db.exists("DocType", "Budget Request Reason"):
		return
	for applies_to, reasons in BUDGET_REQUEST_REASONS.items():
		if frappe.db.exists("Budget Request Reason", {"applies_to": applies_to}):
			continue
		for reason in reasons:
			if not frappe.db.exists("Budget Request Reason", reason):
				frappe.get_doc({"doctype": "Budget Request Reason", "reason": reason, "applies_to": applies_to}).insert(ignore_permissions=True)


def ensure_payment_voucher_reasons():
	if frappe.db.count("Payment Voucher Reason"):
		return
	for reason, direction, attachment in PAYMENT_VOUCHER_REASONS:
		frappe.get_doc(
			{"doctype": "Payment Voucher Reason", "reason": reason, "direction": direction, "requires_attachment": attachment}
		).insert(ignore_permissions=True)


# ERPNext's Budget as Budget Control shows it: its list by cost center, account, amount and fiscal year (the
# company and "budget against" are always the same here), filters to match; on the form no series (one), the
# control actions as one table (control_matrix: the fields behind it hidden) and the revision said on top
# (public/js/budget.js). (doctype, fieldname, property, value, type)
BUDGET_PROPERTIES = [
	("budget_against", "in_list_view", "0", "Check"),
	("budget_against", "in_standard_filter", "0", "Check"),
	("company", "in_list_view", "0", "Check"),
	("company", "in_standard_filter", "0", "Check"),
	("project", "in_standard_filter", "0", "Check"),
	("cost_center", "in_list_view", "1", "Check"),
	("account", "in_standard_filter", "1", "Check"),
	("budget_amount", "in_list_view", "1", "Check"),
	("from_fiscal_year", "in_list_view", "1", "Check"),
	("from_fiscal_year", "in_standard_filter", "1", "Check"),
	("naming_series", "hidden", "1", "Check"),
	# (a short label: the shared label column narrow, the account's name on one line)
	("distribution_frequency", "label", "Distribution", "Data"),
	# (under the distribution's table: its total)
	("budget_distribution_total", "label", "Total", "Data"),
	("revision_of", "hidden", "1", "Check"),
	("section_break_16", "label", "Control Action", "Data"),
	*[
		(fieldname, "hidden", "1", "Check")
		for fieldname in (
			"applicable_on_material_request", "action_if_annual_budget_exceeded_on_mr", "action_if_accumulated_monthly_budget_exceeded_on_mr",
			"applicable_on_purchase_order", "action_if_annual_budget_exceeded_on_po", "action_if_accumulated_monthly_budget_exceeded_on_po",
			"applicable_on_booking_actual_expenses", "action_if_annual_budget_exceeded", "action_if_accumulated_monthly_budget_exceeded",
			"applicable_on_cumulative_expense", "action_if_annual_exceeded_on_cumulative_expense",
			"action_if_accumulated_monthly_exceeded_on_cumulative_expense",
		)
	],
]


def set_budget_ui():
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	if not frappe.db.exists("DocType", "Budget"):
		return
	for fieldname, prop, value, prop_type in BUDGET_PROPERTIES:
		make_property_setter("Budget", fieldname, prop, value, prop_type, validate_fields_for_doctype=False)
	frappe.clear_cache(doctype="Budget")



# a Purchase Invoice's deferred lines as the Expense Request's: the tick in the Items grid (Deferred), its start and
# months in the invoice's Deferred Expense section (deferred_section)
DEFERRED_PROPERTIES = [
	("enable_deferred_expense", "in_list_view", "1", "Check"),
	("enable_deferred_expense", "columns", "1", "Int"),
	("enable_deferred_expense", "label", "Deferred", "Data"),
]


def set_deferred_ui():
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	for fieldname, prop, value, prop_type in DEFERRED_PROPERTIES:
		make_property_setter("Purchase Invoice Item", fieldname, prop, value, prop_type, validate_fields_for_doctype=False)
	frappe.clear_cache(doctype="Purchase Invoice")

# the Bank Account list by what tells its accounts apart (the bank, its number, its ledger account), not its name again
# (the ID carries it), its company (one) or its IBAN (none in Indonesia); a company's account always (a supplier's /
# customer's on its own form: cash_bank.company_bank_only), its Party Details hidden by it
BANK_ACCOUNT_PROPERTIES = [
	("is_company_account", "default", "1", "Text"),
	("is_company_account", "read_only", "1", "Check"),
	("account_name", "in_list_view", "0", "Check"),
	("company", "in_list_view", "0", "Check"),
	("iban", "in_list_view", "0", "Check"),
	("bank", "in_list_view", "1", "Check"),
	("bank_account_no", "in_list_view", "1", "Check"),
]


# the Bank Transaction list as a statement reads: the day, who, its reference, in and out (the description, long as the
# bank writes it, on the form); on the form, the statement's own name / account number labelled short (one label column
# for the whole form: bank_transaction.js), the rule engine's flag and the currency (the account's) hidden, the
# excluded fee without its note
BANK_TRANSACTION_PROPERTIES = [
	("description", "in_list_view", "0", "Check"),
	("date", "in_list_view", "1", "Check"),
	("bank_party_name", "in_list_view", "1", "Check"),
	("bank_party_name", "label", "Name on Statement", "Data"),
	("bank_party_account_number", "label", "Account No. on Statement", "Data"),
	("reference_number", "in_list_view", "1", "Check"),
	("reference_number", "label", "Reference", "Data"),
	("is_rule_evaluated", "hidden", "1", "Check"),
	("currency", "hidden", "1", "Check"),
	("excluded_fee", "description", "", "Text"),
	("company", "in_standard_filter", "0", "Check"),
	("date", "in_standard_filter", "1", "Check"),
]


# "Applicable for Users" and "Filters" become one row: the users table on the left, the
# filters (item groups, the catalogue badges, customer groups) on the right.
#
# The users table is MOVED into the Filters section; only its own, now-empty section is
# hidden. Nothing else may be: in Frappe a Section Break and a Column Break are both
# containers (Column.refresh toggles the whole column wrapper), so hiding either takes
# every field under it off the form.
#
# For the same reason the split uses the stock column_break_25 rather than a break of our
# own — two breaks would make three columns, and the second cannot simply be hidden away.
POS_PROFILE_PROPERTIES = (
	("section_break_15", "hidden", "1", "Check"),
	# Item Groups carries a description and the users table does not, so the two tables
	# sit a line apart. Giving this one a description of its own levels the columns.
	("applicable_for_users", "description", "Only allow these Users to open this POS Profile", "Text"),
)

# Applied in order, each move lifting the field and dropping it back after its anchor.
# A section flows down one column and then the next, so a 2x2 reading order
#     Applicable for Users | Item Groups
#     Katalog Produk       | Customer Groups
# means stacking users + catalogue in the first column and the two tables in the second.
POS_PROFILE_MOVES = (
	("applicable_for_users", "section_break_23"),
	("imogi_prefix_picker", "applicable_for_users"),
	("imogi_item_prefixes", "imogi_prefix_picker"),
	("column_break_25", "imogi_item_prefixes"),
	("item_groups", "column_break_25"),
	("customer_groups", "item_groups"),
)


def set_pos_profile_ui():
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	for fieldname, prop, value, prop_type in POS_PROFILE_PROPERTIES:
		make_property_setter("POS Profile", fieldname, prop, value, prop_type, validate_fields_for_doctype=False)
	frappe.clear_cache(doctype="POS Profile")

	order = [df.fieldname for df in frappe.get_meta("POS Profile", cached=False).fields]
	if {field for move in POS_PROFILE_MOVES for field in move} <= set(order):
		for fieldname, after in POS_PROFILE_MOVES:
			order.remove(fieldname)
			order.insert(order.index(after) + 1, fieldname)
		make_property_setter("POS Profile", None, "field_order", json.dumps(order), "Data", for_doctype=True)
	frappe.clear_cache(doctype="POS Profile")


# Stock Reconciliation: Cost Center back on the form.
#
# ERPNext files cost_center under the Accounting Dimensions section, and that section is hidden on
# this site. A Section Break is a container, so hiding it took Cost Center off the form with it --
# while StockReconciliation.get_gl_entries() still refuses to post without one ("Please enter Cost
# Center"), which left a mandatory field that could not be filled in.
#
# Moved out to sit beside Difference Account, which is where ERPNext's own JSON puts it, rather
# than un-hiding the whole dimensions section: the dimensions were hidden on purpose.
STOCK_RECONCILIATION_MOVES = (("cost_center", "expense_account"),)


def set_stock_reconciliation_ui():
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	order = [df.fieldname for df in frappe.get_meta("Stock Reconciliation", cached=False).fields]
	if {field for move in STOCK_RECONCILIATION_MOVES for field in move} <= set(order):
		for fieldname, after in STOCK_RECONCILIATION_MOVES:
			order.remove(fieldname)
			order.insert(order.index(after) + 1, fieldname)
		make_property_setter(
			"Stock Reconciliation", None, "field_order", json.dumps(order), "Data", for_doctype=True
		)
	frappe.clear_cache(doctype="Stock Reconciliation")


# Our own apps' own doctypes are never touched by set_quick_entry_off() below - only standard
# (frappe/erpnext/hrms/...) master data, the "global master data" this was actually asked for.
OUR_OWN_APPS = ("imogi_finance", "otobitz_integration", "imogi_payroll", "auto_trust", "oto_helpdesk")


def set_quick_entry_off():
	"""Every standard master doctype's own "Add New" jumps straight to the full form, not just
	Customer/Supplier's (reported live first, fixed, then asked for broadly: every piece of global
	master data that still had Quick Entry's own small modal - a few fields, "Edit Full Form" to
	reach the rest - an unwanted extra step everywhere it showed up).

	Queried fresh every migrate (not a fixed list to maintain by hand) against whichever doctypes
	currently have quick_entry=1, aren't a child table or a Single, and aren't one of this site's
	own apps' own doctypes (those are this app's/otobitz_integration's/etc.'s own call, never
	overridden here) - so a newer erpnext/hrms/frappe version's own new quick-entry doctype is
	covered the same way without this needing an update of its own. Harmless on whichever of these
	are never actually created through a quick-entry-triggering "Add New" button to begin with
	(most doctypes that happen to carry quick_entry=1 by default, e.g. core/internal ones) - the
	property setter has nothing to change there either way."""
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	our_own_modules = frappe.get_all("Module Def", filters={"app_name": ["in", OUR_OWN_APPS]}, pluck="name")
	doctypes = frappe.get_all(
		"DocType",
		filters={"quick_entry": 1, "istable": 0, "issingle": 0, "module": ["not in", our_own_modules or [""]]},
		pluck="name",
	)
	for doctype in doctypes:
		make_property_setter(doctype, None, "quick_entry", 0, "Check", for_doctype=True)
		frappe.clear_cache(doctype=doctype)


def set_bank_account_ui():
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	for fieldname, prop, value, prop_type in BANK_ACCOUNT_PROPERTIES:
		make_property_setter("Bank Account", fieldname, prop, value, prop_type, validate_fields_for_doctype=False)
	frappe.clear_cache(doctype="Bank Account")
	for fieldname, prop, value, prop_type in BANK_TRANSACTION_PROPERTIES:
		make_property_setter("Bank Transaction", fieldname, prop, value, prop_type, validate_fields_for_doctype=False)
	# its account right under its date (left column), the status and company on the right; in and out side by side
	# (withdrawal in the right column, its currency hidden there: the account's, IDR; the reference beside the
	# description, over the transaction id; the excluded fee right of the included one)
	frappe.clear_cache(doctype="Bank Transaction")
	order = [df.fieldname for df in frappe.get_meta("Bank Transaction", cached=False).fields]
	moves = (
		("bank_account", "date"),
		("withdrawal", "column_break_7"),
		("reference_number", "column_break_10"),
		("imf_fee_column_break", "included_fee"),
	)
	if {field for move in moves for field in move} <= set(order):
		for fieldname, after in moves:
			order.remove(fieldname)
			order.insert(order.index(after) + 1, fieldname)
		make_property_setter("Bank Transaction", None, "field_order", json.dumps(order), "Data", for_doctype=True)
	frappe.clear_cache(doctype="Bank Transaction")


# ERPNext's Bank Reconciliation Tool's header in two columns: the account (company, bank account, its opening
# balance) and the statement (its dates, its closing balance, the reference-date filter); "Account Opening Balance"
# shortened, its value then whole in the column
def set_bank_reconciliation_ui():
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	make_property_setter("Bank Reconciliation Tool", "account_opening_balance", "label", "Opening Balance", "Data", validate_fields_for_doctype=False)
	order = [
		"company", "bank_account", "account_opening_balance", "column_break_1",
		"bank_statement_from_date", "bank_statement_to_date", "from_reference_date", "to_reference_date",
		"bank_statement_closing_balance", "filter_by_reference_date", "account_currency", "column_break_2",
		"section_break_1", "reconciliation_tool_cards", "reconciliation_tool_dt", "no_bank_transactions",
	]
	# (its third column break out of the header: the Reconcile section's first, its one column)
	order.remove("column_break_2")
	order.insert(order.index("section_break_1") + 1, "column_break_2")
	fields = [df.fieldname for df in frappe.get_meta("Bank Reconciliation Tool", cached=False).fields]
	if set(order) == set(fields):
		make_property_setter("Bank Reconciliation Tool", None, "field_order", json.dumps(order), "Data", for_doctype=True)
	frappe.clear_cache(doctype="Bank Reconciliation Tool")


# ERPNext's Bank Statement Import as the other Cash & Bank documents: its own number (BSI-2026-00001, not "Bank
# Statement Import on <its timestamp>"), its list by the statement's period, lines and totals, the account, the status
# and the file (its document type and import type always the same), the latest period first, filtered by the account
# and the status; the MT940 tick's label spelled right
BANK_STATEMENT_IMPORT_PROPERTIES = [
	("bank_account", "in_list_view", "1", "Check"),
	("bank_account", "in_standard_filter", "1", "Check"),
	("status", "in_standard_filter", "1", "Check"),
	("reference_doctype", "in_list_view", "0", "Check"),
	("import_type", "in_list_view", "0", "Check"),
	("import_mt940_fromat", "label", "Import MT940 Format", "Data"),
]


def set_bank_statement_import_ui():
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	for fieldname, prop, value, prop_type in BANK_STATEMENT_IMPORT_PROPERTIES:
		make_property_setter("Bank Statement Import", fieldname, prop, value, prop_type, validate_fields_for_doctype=False)
	make_property_setter("Bank Statement Import", None, "naming_rule", "Expression (old style)", "Data", for_doctype=True)
	make_property_setter("Bank Statement Import", None, "autoname", "BSI-.YYYY.-.#####", "Data", for_doctype=True)
	# the latest statement first (by its period, not when it was uploaded)
	make_property_setter("Bank Statement Import", None, "sort_field", "statement_to", "Data", for_doctype=True)
	make_property_setter("Bank Statement Import", None, "sort_order", "DESC", "Data", for_doctype=True)
	# Company and Bank Account in the left column, as ERPNext has them (the upload card the right one's:
	# bank_statement_import.js): no field order of ours
	frappe.db.delete("Property Setter", {"doc_type": "Bank Statement Import", "property": "field_order"})
	frappe.clear_cache(doctype="Bank Statement Import")


# Budget Control in ERPNext's own Budget sidebar (Accounting > Budget), beside its Budget and Budget Variance:
# (link to insert after, new link, link type, label). Again after every migrate: the sidebar is synced from
# ERPNext's JSON.
BUDGET_SIDEBAR_LINKS = [
	("Budget", "Budget Plan", "DocType", "Budget Plan", "table-properties"),
	("Budget Plan", "Additional Budget Request", "DocType", "Additional Budget Request", "circle-plus"),
	("Additional Budget Request", "Budget Reclass Request", "DocType", "Budget Reclass Request", "arrow-left-right"),
	("Budget Variance Report", "Budget Control Dashboard", "Report", "Budget Control Dashboard", "chart-pie"),
	("Budget Control Dashboard", "Budget Control Settings", "DocType", "Budget Control Settings", "settings"),
]


def insert_sidebar_links(doc, links):
	"""Each link (after the link it follows, or at the end) unless there: whether the sidebar changed."""
	changed = False
	for after, link_to, link_type, label, icon in links:
		existing = next((row for row in doc.items if row.link_to == link_to), None)
		if existing:
			# (an icon given later)
			if not existing.icon:
				existing.icon = icon
				changed = True
			continue
		if not frappe.db.exists(link_type, link_to):
			continue
		anchor = next((row for row in doc.items if row.link_to == after), None)
		row = doc.append(
			"items",
			{
				"type": "Link",
				"link_type": link_type,
				"link_to": link_to,
				"label": label,
				"icon": icon,
				"child": anchor.child if anchor else 0,
				"indent": anchor.indent if anchor else 0,
				"collapsible": 1,
			},
		)
		doc.items.remove(row)
		doc.items.insert(doc.items.index(anchor) + 1 if anchor else len(doc.items), row)
		changed = True
	return changed


def save_sidebar(doc):
	for idx, item in enumerate(doc.items, start=1):
		item.idx = idx
	doc.save(ignore_permissions=True)


# Tax & Compliance in ERPNext's own Taxes sidebar (Accounting > Taxes): (link to insert after, new link, link
# type, label, icon); again after every migrate (the sidebar is synced from ERPNext's JSON)
TAX_SIDEBAR_LINKS = [
	("Item Tax Template", "Tax Period Closing", "DocType", "Tax Period Closing", "calendar-check"),
	("Tax Period Closing", "Tax Payment Batch", "DocType", "Tax Payment Batch", "wallet"),
	("Lower Deduction Certificate", "Tax Profile", "DocType", "Tax Profile", "landmark"),
	("Tax Withholding Details", "VAT Input Register", "Report", "VAT Input Register", "file-spreadsheet"),
	("VAT Input Register", "VAT Output Register", "Report", "VAT Output Register", "file-spreadsheet"),
]


def add_tax_sidebar_links():
	if not frappe.db.exists("Workspace Sidebar", "Taxes"):
		return
	doc = frappe.get_doc("Workspace Sidebar", "Taxes")
	if insert_sidebar_links(doc, TAX_SIDEBAR_LINKS):
		save_sidebar(doc)


# Import Data in the Selling sidebar's Setup section -- the bulk uploads (stock opname, and the
# product/BOM/price sheet) in the one place the masters they write already live. Re-applied after
# every migrate for the same reason as the others: the sidebar is synced from ERPNext's own JSON.
SELLING_SIDEBAR_LINKS = [
	("Shipping Rule", "imogi-data-import", "Page", "Import Data", "upload"),
]


def add_selling_sidebar_links():
	if not frappe.db.exists("Workspace Sidebar", "Selling"):
		return
	doc = frappe.get_doc("Workspace Sidebar", "Selling")
	if insert_sidebar_links(doc, SELLING_SIDEBAR_LINKS):
		save_sidebar(doc)


def add_budget_sidebar_links():
	if not frappe.db.exists("Workspace Sidebar", "Budget"):
		return
	doc = frappe.get_doc("Workspace Sidebar", "Budget")
	changed = insert_sidebar_links(doc, BUDGET_SIDEBAR_LINKS)
	# ERPNext's Budget as Account Budget: one account's budget (a Budget Plan's line)
	for row in doc.items:
		if row.link_to == "Budget" and row.link_type == "DocType" and row.label != "Account Budget":
			row.label = "Account Budget"
			changed = True
	# the Budget Plan above it (where budgets are made)
	budget = next((row for row in doc.items if row.link_to == "Budget" and row.link_type == "DocType"), None)
	plan = next((row for row in doc.items if row.link_to == "Budget Plan"), None)
	if budget and plan and doc.items.index(plan) > doc.items.index(budget):
		doc.items.remove(plan)
		doc.items.insert(doc.items.index(budget), plan)
		changed = True
	if changed:
		save_sidebar(doc)


# the names users see (breadcrumbs, buttons, titles), shorter than the doctype's own (as the sidebar's)
DISPLAY_NAMES = {"Administrative Payment Voucher": "Payment Voucher"}


def ensure_display_names():
	"""An English translation of each (insert-only: one changed by hand stays)."""
	for source, shown in DISPLAY_NAMES.items():
		if not frappe.db.exists("Translation", {"language": "en", "source_text": source}):
			frappe.get_doc({"doctype": "Translation", "language": "en", "source_text": source, "translated_text": shown}).insert(
				ignore_permissions=True
			)


def ensure_role(name, description):
	if frappe.db.exists("Role", name):
		return
	frappe.get_doc({"doctype": "Role", "role_name": name, "desk_access": 1, "description": description}).insert(
		ignore_permissions=True
	)
