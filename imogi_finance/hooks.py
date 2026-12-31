app_name = "imogi_finance"
app_title = "Imogi Finance"
app_publisher = "Imogi Indonesia"
app_description = "Finance operations for Indonesian companies: expense approval, budget control, treasury and tax"
app_email = "imogi.indonesia@gmail.com"
app_license = "mit"

# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "imogi_finance",
# 		"logo": "/assets/imogi_finance/logo.png",
# 		"title": "Imogi Finance",
# 		"route": "/imogi_finance",
# 		"has_permission": "imogi_finance.api.permission.has_app_permission"
# 	}
# ]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# (the desk-wide theme is below, with the scripts: it needs _asset, which is defined further down)
# the sidebar's sections closed on opening (public/js/imogi_sidebar.js, served as it is: no build)
# the budget requests turned off (Budget Control Settings): their menus hidden (imogi_sidebar.js)
extend_bootinfo = "imogi_finance.imogi_finance.doctype.budget_control_settings.budget_control_settings.boot"
# nginx serves /assets with `Cache-Control: max-age=31536000` — a year — and these plain
# files keep the same name forever, so a browser that has seen one never asks again and a
# deploy is invisible until the user clears their cache. Frappe's own bundles escape this
# because `bench build` hashes their filenames; a file served as-is has nothing to change.
#
# So stamp each URL with the file's mtime. hooks.py is imported once per worker, which is
# exactly the restart a JS change already needs (gunicorn runs --preload), so the stamp
# moves on every deploy and on no other occasion.
def _asset(path, kind="js"):
	import os

	full = os.path.join(os.path.dirname(__file__), "public", kind, path)
	url = f"/assets/imogi_finance/{kind}/{path}"
	try:
		return f"{url}?v={int(os.path.getmtime(full))}"
	except OSError:
		# a missing file is the build's problem, not a reason to fail boot
		return url


# the desk-wide theme (ported from Auto Trust's design, trimmed to what this app owns: no Sales /
# Purchase Order, Item, RFQ etc. styling, no Reset Data button) - served as it is, no build.
#
# This line used to be a bare URL, and that is worth a sentence: everything written above about the
# year-long cache applies to the stylesheet exactly as it does to the scripts, and it was the one
# file not carrying the stamp. An edit to it reached nobody who had already opened the desk once --
# the page kept its old CSS through every ordinary navigation, so a change looked like it had simply
# not been deployed.
app_include_css = [_asset("imogi_finance.bundle.css", "css"), _asset("report_modern.css", "css")]


app_include_js = [
	_asset("imogi_sidebar.js"),
	_asset("budget_names.js"),
	_asset("budget_variance.js"),
	_asset("tax_withholding.js"),
	# generic desk UX polish (list views, reports, form chrome), served as-is: no build
	_asset("list_view_columns.js"),
	_asset("list_avatar.js"),
	_asset("list_filter_fit.js"),
	_asset("list_quick_filters.js"),
	_asset("list_transient_filters.js"),
	_asset("report_chart_toggle.js"),
	_asset("report_fit_width.js"),
	_asset("report_view_fit.js"),
	# (every query report in one design, in place of report_filter_layout.js: user 2026-12-31, as on the Imogi Transport site)
	_asset("report_modern.js"),
	_asset("desktop_type_to_search.js"),
	_asset("form_sidebar_menu.js"),
	_asset("form_header.js"),
	_asset("form_number.js"),
	_asset("form_title_room.js"),
	_asset("form_tabs_overflow.js"),
	_asset("image_view_cards.js"),
	_asset("link_told.js"),
	_asset("form_utils.js"),
	_asset("form_smart_buttons.js"),
	_asset("data_exporter_fluent.js"),
	_asset("print_format_by_doc.js"),
	_asset("mobile_sidebar.js"),
	_asset("purchase_order_bulk_bill.js"),
	_asset("purchase_invoice_bulk_payment.js"),
	_asset("purchase_receipt_edit_rates.js"),
	# reset_testing.js disabled: a floating button, shown to every Administrator on
	# every single page, that permanently deletes ALL transaction data of every
	# company on the site. Built for a UAT environment (rcm) - this site is
	# otoexpert.imogi.co.id's own live production data, not a testing ground, and
	# there is no per-site gate in the code distinguishing the two. See
	# reset_testing.py's own reset_transactions() for the matching server-side
	# disable (defense in depth: even if this JS line is ever re-added by a future
	# merge, the whitelisted method itself still refuses to run here).
	# _asset("reset_testing.js"),
	_asset("list_company_default.js"),
	_asset("list_search_bar.js"),
	# generic: a grid's Check column toggles on the first click, same as every other fieldtype
	# there already does - not just Deferred/is_deferred, every Check column in every grid
	_asset("grid_check_toggle.js"),
	# generic: drag to resize any child-table grid column (no native support for this)
	_asset("grid_column_resize.js"),
	# generic: Item Code grid columns show the item name instead of the code
	_asset("item_code_show_name.js"),
	# POS: stock badge on paket/BOM cards, filled from producible_qty() not is_stock_item
	_asset("pos_card_stock.js"),
	# POS: one card per variant template, size picked in a dialog
	_asset("pos_variant.js"),
	# POS: amber nudge while a bill is still on the placeholder customer
	_asset("pos_customer_nudge.js"),
	# POS: dynamic QRIS checkout via Xendit
	_asset("pos_xendit_qris.js"),
	# POS: branch badge opens Close POS (proper close-then-reopen to switch branch)
	_asset("pos_branch_switch.js"),
	# POS: item card shows the full name instead of truncating at 18 chars
	_asset("pos_card_text.js"),
	# POS: Add Discount offers the named discounts (IMOGI POS Discount) instead of a blank box
	_asset("pos_discount.js"),
]

# include js, css files in header of web template
# web_include_css = "/assets/imogi_finance/css/imogi_finance.css"
# web_include_js = "/assets/imogi_finance/js/imogi_finance.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "imogi_finance/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# the Tax Invoice tab / section (tax_invoice_tab.js): served as it is, no build
doctype_js = {
	# badge picker for the item-code prefixes an outlet sells
	"POS Profile": "public/js/pos_profile.js",
	"BOM": "public/js/bom.js",
	"Expense Request": ["public/js/document_view.js", "public/js/tax_invoice_tab.js", "public/js/budget_panel.js", "public/js/approval_steps.js", "public/js/deferred_expense.js", "public/js/accrual_match.js", "public/js/imf_layout.js"],
	"Administrative Payment Voucher": ["public/js/document_view.js", "public/js/budget_panel.js", "public/js/approval_steps.js", "public/js/deferred_expense.js", "public/js/accrual_match.js", "public/js/imf_layout.js"],
	"Tax Invoice OCR Upload": "public/js/imf_layout.js",
	"Tax Payment Batch": "public/js/document_view.js",
	"Internal Charge": ["public/js/document_view.js", "public/js/approval_steps.js"],
	"Transfer Application": ["public/js/document_view.js", "public/js/approval_steps.js"],
	"Cash Bank Daily Report": "public/js/document_view.js",
	"Bank Transaction": ["public/js/document_view.js", "public/js/bank_transaction.js"],
	"Bank Account": "public/js/bank_account.js",
	"Bank Statement Import": "public/js/bank_statement_import.js",
	"Bank Reconciliation Tool": "public/js/bank_reconciliation_tool.js",
	"Budget": ["public/js/budget_control_matrix.js", "public/js/budget.js"],
	"Budget Plan": "public/js/budget_control_matrix.js",
	"Budget Control Settings": "public/js/budget_control_matrix.js",
	"Additional Budget Request": ["public/js/budget_request.js", "public/js/approval_steps.js"],
	"Accrual Release Request": ["public/js/approval_steps.js"],
	"CG Register": "public/js/document_view.js",
	"CG Clearing": ["public/js/document_view.js", "public/js/approval_steps.js"],
	"Budget Reclass Request": ["public/js/budget_request.js", "public/js/approval_steps.js"],
	"Purchase Invoice": ["public/js/document_view.js", "public/js/tax_invoice_tab.js", "public/js/purchase_invoice.js", "public/js/deferred_expense.js", "public/js/accrual_match.js", "public/js/imf_layout.js"],
	"Sales Invoice": ["public/js/tax_invoice_tab.js", "public/js/customer_receipt_button.js"],
	"Sales Order": ["public/js/customer_receipt_button.js", "public/js/sales_order_column_picker.js"],
	"Request for Quotation": ["public/js/tax_invoice_tab.js", "public/js/approval_steps.js", "public/js/purchase_approval.js"],
	"Purchase Order": ["public/js/approval_steps.js", "public/js/purchase_approval.js"],
	"Supplier Quotation": ["public/js/approval_steps.js", "public/js/purchase_approval.js"],
}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# ERPNext's Budget list as Budget Control shows it; the Bank Transaction / Bank Statement Import lists as Cash & Bank's
doctype_list_js = {"Budget": "public/js/budget_list.js", "Bank Account": "public/js/bank_account_list.js", "Bank Transaction": "public/js/bank_transaction_list.js", "Bank Statement Import": "public/js/bank_statement_import_list.js", "Payment Entry": "public/js/payment_entry_list.js", "Journal Entry": "public/js/journal_entry_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "imogi_finance/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Jinja
# ----------

# add methods and filters to jinja environment
# (Indonesian amounts in words and dates; the Customer Receipt's print)
jinja = {
	"methods": [
		"imogi_finance.jinja.imf_tanggal",
		"imogi_finance.jinja.imf_terbilang",
		"imogi_finance.jinja.imf_receipt_print",
		"imogi_finance.jinja.imf_payment_letter",
		"imogi_finance.jinja.imf_transfer_print",
		# the POS receipt's per-prefix branding (logo, brand name, header/footer)
		"imogi_finance.receipt.imf_struk",
		"imogi_finance.receipt.imf_jam",
	],
}
# jinja = {
# 	"methods": "imogi_finance.utils.jinja_methods",
# 	"filters": "imogi_finance.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "imogi_finance.install.before_install"
# after_install = "imogi_finance.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "imogi_finance.uninstall.before_uninstall"
# after_uninstall = "imogi_finance.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "imogi_finance.utils.before_app_install"
# after_app_install = "imogi_finance.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "imogi_finance.utils.before_app_uninstall"
# after_app_uninstall = "imogi_finance.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "imogi_finance.build.after_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "imogi_finance.notifications.get_notification_config"

# Awesome Bar
# -----------
# Extra search results: list of dicts with label, description, route, index.
# route: ["List", "ToDo"], "/desk/docs/some/page", or "https://example.com"
# awesomebar_search = ["imogi_finance.search.awesomebar_results"]

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

# a payment voucher's deferred lines: the months ended expensed (Purchase Invoices': ERPNext's own monthly run)
scheduler_events = {
	"monthly_long": ["imogi_finance.deferred_expense.book_due_months"],
	# (money of an unknown sender waiting too long)
	"daily": ["imogi_finance.cg_special.remind"],
}

# scheduler_events = {
# 	"all": [
# 		"imogi_finance.tasks.all"
# 	],
# 	"daily": [
# 		"imogi_finance.tasks.daily"
# 	],
# 	"hourly": [
# 		"imogi_finance.tasks.hourly"
# 	],
# 	"weekly": [
# 		"imogi_finance.tasks.weekly"
# 	],
# 	"monthly": [
# 		"imogi_finance.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "imogi_finance.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
# extend_doctype_class = {
# 	"Task": "imogi_finance.custom.task.CustomTaskMixin"
# }

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "imogi_finance.event.get_events"
# }
# a BOM named after the item it makes ("BOM-PAKET KOMPLIT - IKAN LELE GORENG (Nasi Putih)"),
# not after its code ("BOM-PLT-038-STD-001")
override_doctype_class = {
	"BOM": "imogi_finance.bom_name.IMOGIBOM",
	# The branch picker that needed this is gone, so ERPNext's one-open-session-per-user rule is
	# back in force. imogi_finance/pos_opening.py is kept: re-add the line below to let an
	# administrator hold a session open at several branches again.
	# "POS Opening Entry": "imogi_finance.pos_opening.IMOGIPOSOpeningEntry",
}

# the Bank Reconciliation Tool's transactions and proposed vouchers with the party's name
override_whitelisted_methods = {
	"erpnext.accounts.doctype.bank_reconciliation_tool.bank_reconciliation_tool.get_bank_transactions": "imogi_finance.bank_reconciliation.get_bank_transactions",
	"erpnext.accounts.doctype.bank_reconciliation_tool.bank_reconciliation_tool.get_linked_payments": "imogi_finance.bank_reconciliation.get_linked_payments",
	# "Create Voucher" -> Journal Entry. Intercepted by NAME, so whichever shape of dialog_manager.js this site's
	# ERPNext ships, the server still runs ours: the entry is written for what is left to match rather than for the
	# whole transaction, and it carries the cost center. The JS patch beside it hangs off voucher_types, which
	# exists only from a later ERPNext than some sites run -- where it is missing the patch silently does nothing
	# and ERPNext's own function posts the full amount. No recursion: ours reaches ERPNext by a Python import.
	"erpnext.accounts.doctype.bank_reconciliation_tool.bank_reconciliation_tool.create_journal_entry_bts": "imogi_finance.bank_reconciliation.create_journal_entry_bts",
	# POS grid: hide variants, show their template as a single clickable card
	"erpnext.selling.page.point_of_sale.point_of_sale.get_items": "imogi_finance.pos_variant.get_items",
	# Export Data: a child table nobody picked a column from stops padding the file with blank rows
	"frappe.core.doctype.data_import.data_import.download_template": "imogi_finance.data_export.download_template",
	# a Link field's list: date, amount, whose it is beside each document (link_told.py; Frappe's own search, told)
	"frappe.desk.search.search_link": "imogi_finance.link_told.search_link",
	"frappe.desk.search.search_widget": "imogi_finance.link_told.search_widget",
}
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# Purchase Invoice > Connections: its Expense Request and payments only
override_doctype_dashboards = {
	"Purchase Invoice": "imogi_finance.imogi_finance.doctype.expense_request.expense_request.purchase_invoice_dashboard",
}

# override_doctype_dashboards = {
# 	"Task": "imogi_finance.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["imogi_finance.utils.before_request"]
# after_request = ["imogi_finance.utils.after_request"]

# Job Events
# ----------
# before_job = ["imogi_finance.utils.before_job"]
# after_job = ["imogi_finance.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"imogi_finance.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []



# Setup
after_install = "imogi_finance.setup.after_migrate"
after_migrate = "imogi_finance.setup.after_migrate"

doc_events = {
	# a submitted BOM's components are editable (bom_edit.enable_inline_edit); validate() does not run
	# on an update after submit, so the costs and Exploded Items are recomputed here, parents included
	"BOM": {"on_update_after_submit": "imogi_finance.bom_edit.recompute"},
	# a POS sale takes its ingredients out of stock: ERPNext deducts the item sold, never the
	# recipe behind it, and the catalogue is almost entirely non-stock (see pos_backflush.py)
	"POS Invoice": {
		# PB1 belongs to the outlet that sold, not to the Head Office the shared tax template
		# names - see pos_cost_center.py
		"validate": "imogi_finance.pos_cost_center.set_tax_cost_center",
		"on_submit": "imogi_finance.pos_backflush.on_submit",
		"on_cancel": "imogi_finance.pos_backflush.on_cancel",
	},
	# the company's own accounts only (a supplier's / customer's on its form)
	"Bank Account": {"validate": "imogi_finance.cash_bank.company_bank_only"},
	# a bank's own statement file (as KlikBCA Bisnis gives it) checked and read into the table the import reads
	"Bank Statement Import": {
		"before_validate": "imogi_finance.bank_statement.before_validate",
		"validate": "imogi_finance.bank_statement.validate",
	},
	# a cost center's budget: by a Budget Plan or a budget request only
	"Budget": {"before_insert": "imogi_finance.budget_control.guard_new_budget"},
	# a budget request turned off (Budget Control Settings): none new
	"Additional Budget Request": {
		"before_insert": "imogi_finance.imogi_finance.doctype.budget_control_settings.budget_control_settings.guard_request"
	},
	"Budget Reclass Request": {
		"before_insert": "imogi_finance.imogi_finance.doctype.budget_control_settings.budget_control_settings.guard_request"
	},
	"Expense Request": {
		"on_update": "imogi_finance.tax_invoice_check.sync_upload",
		"on_cancel": "imogi_finance.tax_invoice_check.sync_upload",
		"after_delete": "imogi_finance.tax_invoice_check.sync_upload",
	},
	"Purchase Invoice": {
		"on_update": "imogi_finance.tax_invoice_check.sync_upload",
		"on_update_after_submit": "imogi_finance.tax_invoice_check.sync_upload",
		"after_delete": "imogi_finance.tax_invoice_check.sync_upload",
		"before_validate": [
			"imogi_finance.tax_invoice_check.take_from_purchase_request",
			"imogi_finance.tax_invoice_check.apply_ppn_rounding",
			"imogi_finance.imogi_finance.doctype.expense_request.expense_request.apply_pph_category",
			"imogi_finance.imogi_finance.doctype.expense_request.expense_request.set_pph_base",
			"imogi_finance.deferred_expense.set_prepaid_accounts",
		],
		"validate": [
			"imogi_finance.imogi_finance.doctype.expense_request.expense_request.set_ppn_summary",
			"imogi_finance.tax_invoice_check.validate",
			"imogi_finance.purchase_approval.check_purchase_order",
			# its lines billing what was accrued: their accruals
			"imogi_finance.accrual.prepare",
		],
		"before_update_after_submit": "imogi_finance.tax_invoice_check.validate",
		"before_submit": [
			"imogi_finance.tax_invoice_check.before_submit",
			# (last, and before ERPNext books the invoice in on_submit: the budget is checked with the accrual out of it)
			"imogi_finance.accrual.clear",
		],
		"on_submit": [
			"imogi_finance.accrual.finalize",
			"imogi_finance.imogi_finance.doctype.expense_request.expense_request.update_from_invoice",
			"imogi_finance.payment_state.recompute_for_invoice",
		],
		"on_cancel": [
			"imogi_finance.imogi_finance.doctype.expense_request.expense_request.update_from_invoice",
			"imogi_finance.tax_invoice_check.sync_upload",
			"imogi_finance.payment_state.recompute_for_invoice",
			# (after its own entries and its request's status: the accrual's reversal)
			"imogi_finance.accrual.restore",
		],
		# a write-off / discount can move outstanding_amount without a Payment Entry ever changing
		"on_update_after_submit": ["imogi_finance.tax_invoice_check.sync_upload", "imogi_finance.payment_state.recompute_for_invoice"],
	},
	"Sales Invoice": {
		# (what of it was paid from a Customer Guarantee, for its totals)
		"onload": "imogi_finance.cg_clearing.invoice_onload",
		"on_cancel": [
			"imogi_finance.tax_invoice_check.sync_upload",
			"imogi_finance.pos_bom_stock.reverse_bom_stock",
			"imogi_finance.pos_discount.cancel_discount_journal",
			"imogi_finance.payment_state.recompute_for_invoice",
		],
		"on_update": "imogi_finance.tax_invoice_check.sync_upload",
		# a write-off / discount can move outstanding_amount without a Payment Entry ever changing
		"on_update_after_submit": ["imogi_finance.tax_invoice_check.sync_upload", "imogi_finance.payment_state.recompute_for_invoice"],
		"after_delete": "imogi_finance.tax_invoice_check.sync_upload",
		"validate": "imogi_finance.tax_invoice_check.validate",
		"before_update_after_submit": "imogi_finance.tax_invoice_check.validate",
		"before_submit": "imogi_finance.tax_invoice_check.before_submit",
		# a BOM-based line (products_maintain_stock is off for these - product_import.py)
		# has nothing of its own for update_stock to move; this moves its raw materials
		# instead, see pos_bom_stock.py
		"on_submit": ["imogi_finance.pos_bom_stock.deduct_bom_stock", "imogi_finance.payment_state.recompute_for_invoice"],
	},
	# consolidation flattens the POS discount into the item rate before any GL entry exists, so
	# the potongan is booked back out of revenue by its own entry - pos_discount.py. It runs from
	# the merge log and not from the invoice: update_pos_invoices(), which links the POS Invoices
	# to the consolidated one, is called after that invoice is already submitted.
	"POS Invoice Merge Log": {
		"on_submit": "imogi_finance.pos_discount.post_from_merge_log",
	},
	# the purchase request (Auto Trust's used-car RFQ): its tax invoice as the Expense Request's
	"Request for Quotation": {
		"on_update": "imogi_finance.tax_invoice_check.sync_upload",
		"on_cancel": [
			"imogi_finance.tax_invoice_check.sync_upload",
			"imogi_finance.purchase_approval.cancel",
		],
		"after_delete": "imogi_finance.tax_invoice_check.sync_upload",
		"validate": "imogi_finance.tax_invoice_check.validate",
		"before_submit": [
			"imogi_finance.tax_invoice_check.before_submit",
			"imogi_finance.purchase_approval.start",
		],
	},
	# approved on its Request for Quotation, else itself (purchase_approval.py); received / invoiced once approved
	"Purchase Order": {
		"before_submit": "imogi_finance.purchase_approval.start",
		"on_cancel": "imogi_finance.purchase_approval.cancel",
	},
	# a vendor's own offer - always goes through its approvers itself (purchase_approval.py), the same
	# Purchase (RFQ/PO) rules as Request for Quotation / Purchase Order
	"Supplier Quotation": {
		"before_submit": "imogi_finance.purchase_approval.start",
		"on_cancel": "imogi_finance.purchase_approval.cancel",
	},
	"Purchase Receipt": {
		"validate": "imogi_finance.purchase_approval.check_purchase_order",
	},
	# a payment voucher's Journal Entry cancelled on its own: the voucher back to Approved
	"Journal Entry": {
		# a cash / bank account's closed day (Cash Bank Daily Report): nothing posted or cancelled on it
		"before_submit": "imogi_finance.cash_bank.check_closed_day",
		"before_cancel": "imogi_finance.cash_bank.check_closed_day",
		"on_cancel": [
			"imogi_finance.imogi_finance.doctype.administrative_payment_voucher.administrative_payment_voucher.journal_entry_cancelled",
			"imogi_finance.imogi_finance.doctype.internal_charge.internal_charge.journal_entry_cancelled",
			# (an accrual's adjustment: its estimate as before)
			"imogi_finance.accrual.adjustment_cancelled",
		],
	},
	"Payment Entry": {
		"before_submit": "imogi_finance.cash_bank.check_closed_day",
		"before_cancel": "imogi_finance.cash_bank.check_closed_day",
		# (a customer's payment through their Customer Receipt, which follows it)
		"validate": [
			"imogi_finance.imogi_finance.doctype.expense_request.expense_request.set_payment_expense_request",
			"imogi_finance.customer_receipt.validate_payment",
		],
		"on_submit": [
			"imogi_finance.imogi_finance.doctype.expense_request.expense_request.update_from_payment",
			"imogi_finance.customer_receipt.on_payment_change",
			"imogi_finance.transfer_application.on_payment_change",
			"imogi_finance.payment_state.recompute_for_payment_entry",
		],
		"on_cancel": [
			"imogi_finance.imogi_finance.doctype.expense_request.expense_request.update_from_payment",
			"imogi_finance.customer_receipt.on_payment_change",
			"imogi_finance.transfer_application.on_payment_change",
			"imogi_finance.payment_state.recompute_for_payment_entry",
		],
		# the Payment Reconciliation tool's own reconcile() saves an already-submitted Payment Entry
		# in place (new/changed references, no re-submit) - this is what that actually triggers, not on_submit
		"on_update_after_submit": "imogi_finance.payment_state.recompute_for_payment_entry",
	},
	# a statement's withdrawal matched with a Transfer Application's payment (Transfer Application Settings)
	"Bank Transaction": {
		"on_submit": "imogi_finance.transfer_application.match_bank_transaction",
		# (money received from a sender not known: Create > Customer Guarantee)
		"onload": "imogi_finance.customer_guarantee.transaction_onload",
	},
}


# Reset Data Testing: keep these imogi setup/master doctypes when wiping company transactions
company_data_to_be_ignored = ["Approval Setting", "Tax Profile", "Budget Plan"]
