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
# (app_include_css is set below, once _asset exists: the stylesheet needs the same cache stamp as the scripts)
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
def _asset(path, folder="js"):
	import os

	full = os.path.join(os.path.dirname(__file__), "public", folder, path)
	url = f"/assets/imogi_finance/{folder}/{path}"
	try:
		return f"{url}?v={int(os.path.getmtime(full))}"
	except OSError:
		# a missing file is the build's problem, not a reason to fail boot
		return url


# The desk-wide theme (ported from Auto Trust's design, trimmed to what this app owns), served as it is,
# no build -- and therefore stamped exactly like the scripts above it.
#
# This line used to be a bare URL, and that cost days: nginx serves it with a year's cache, so every
# edit to the stylesheet was invisible to any browser that had already seen it. The page kept its old
# CSS on every ordinary navigation and only picked up the new one on a hard reload, which looked for
# all the world like a bug in the rules themselves ("muncul, hilang, muncul").
app_include_css = _asset("imogi_finance.bundle.css", "css")


app_include_js = [
	# only defines a function; the navbar row that calls it exists in the dev database alone
	_asset("dev_mirror.js"),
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
	_asset("report_filter_layout.js"),
	_asset("desktop_type_to_search.js"),
	_asset("form_sidebar_menu.js"),
	_asset("form_header.js"),
	_asset("form_title_room.js"),
	_asset("form_tabs_overflow.js"),
	_asset("image_view_cards.js"),
	_asset("form_utils.js"),
	_asset("form_smart_buttons.js"),
	# every download in the desk as a spreadsheet instead of CSV (excel_download.py)
	_asset("excel_download.js"),
	_asset("data_exporter_fluent.js"),
	_asset("print_format_by_doc.js"),
	_asset("mobile_sidebar.js"),
	_asset("list_company_default.js"),
	_asset("list_search_bar.js"),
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
	"Expense Request": ["public/js/document_view.js", "public/js/tax_invoice_tab.js", "public/js/budget_panel.js", "public/js/approval_steps.js", "public/js/deferred_expense.js", "public/js/imf_layout.js"],
	"Administrative Payment Voucher": ["public/js/document_view.js", "public/js/budget_panel.js", "public/js/approval_steps.js", "public/js/deferred_expense.js", "public/js/imf_layout.js"],
	"Tax Invoice OCR Upload": "public/js/imf_layout.js",
	"Tax Payment Batch": "public/js/document_view.js",
	"Internal Charge": ["public/js/document_view.js", "public/js/approval_steps.js"],
	"Transfer Application": ["public/js/document_view.js", "public/js/approval_steps.js"],
	"Cash Bank Daily Report": "public/js/document_view.js",
	"Bank Transaction": ["public/js/document_view.js", "public/js/bank_transaction.js"],
	"Bank Account": "public/js/bank_account.js",
	"Bank Statement Import": "public/js/bank_statement_import.js",
	"Bank Reconciliation Tool": "public/js/bank_reconciliation_tool.js",
	# the depreciation schedule's table is built while its tab is still hidden, so it measures
	# itself as having no room and draws only a few of its months (public/js/asset.js)
	"Asset": "public/js/asset.js",
	# the unit field offers only what the item has a conversion for (public/js/uom_filter.js);
	# uom_guard.py still refuses the ones that get past it by another route
	"Purchase Receipt": "public/js/uom_filter.js",
	"Material Request": "public/js/uom_filter.js",
	"Stock Entry": "public/js/uom_filter.js",
	"Budget": ["public/js/budget_control_matrix.js", "public/js/budget.js"],
	"Budget Plan": "public/js/budget_control_matrix.js",
	"Budget Control Settings": "public/js/budget_control_matrix.js",
	"Additional Budget Request": ["public/js/budget_request.js", "public/js/approval_steps.js"],
	"Budget Reclass Request": ["public/js/budget_request.js", "public/js/approval_steps.js"],
	"Purchase Invoice": ["public/js/document_view.js", "public/js/tax_invoice_tab.js", "public/js/purchase_invoice.js", "public/js/deferred_expense.js", "public/js/imf_layout.js", "public/js/uom_filter.js"],
	"Sales Invoice": ["public/js/tax_invoice_tab.js", "public/js/customer_receipt_button.js"],
	"Sales Order": "public/js/customer_receipt_button.js",
	"Request for Quotation": ["public/js/tax_invoice_tab.js", "public/js/approval_steps.js", "public/js/purchase_approval.js"],
	"Purchase Order": ["public/js/approval_steps.js", "public/js/purchase_approval.js", "public/js/uom_filter.js"],
	# the Bank Entry journal's approval (bank_entry_approval.py)
	"Journal Entry": ["public/js/approval_steps.js", "public/js/bank_entry_approval.js"],
}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# ERPNext's Budget list as Budget Control shows it; the Bank Transaction / Bank Statement Import lists as Cash & Bank's
doctype_list_js = {"Budget": "public/js/budget_list.js", "Bank Account": "public/js/bank_account_list.js", "Bank Transaction": "public/js/bank_transaction_list.js", "Bank Statement Import": "public/js/bank_statement_import_list.js", "Payment Entry": "public/js/payment_entry_list.js", "Journal Entry": "public/js/journal_entry_list.js", "Purchase Order": "public/js/purchase_order_list.js"}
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
		# the company logo inlined as a data URI: the stored one is a private file on http://
		"imogi_finance.jinja.imf_logo",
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
	# POS grid: hide variants, show their template as a single clickable card
	"erpnext.selling.page.point_of_sale.point_of_sale.get_items": "imogi_finance.pos_variant.get_items",
	# Export Data: a child table nobody picked a column from stops padding the file with blank rows
	"frappe.core.doctype.data_import.data_import.download_template": "imogi_finance.data_export.download_template",
	# the last three downloads that built a CSV on the server and offered no choice, so no default
	# could be changed: they answer with a workbook now (excel_download.py). Serial and Batch
	# Bundle's CSV template is deliberately not here -- its own uploader reads CSV.
	"frappe.core.doctype.data_import.data_import.download_errored_template": "imogi_finance.excel_download.download_errored_template",
	"frappe.core.doctype.data_import.data_import.download_import_log": "imogi_finance.excel_download.download_import_log",
	"erpnext.manufacturing.doctype.production_plan.production_plan.download_raw_materials": "imogi_finance.excel_download.download_raw_materials",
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
	# a promo's own dates: the two it carries have to make a period (product_bundle.py)
	"Product Bundle": {"validate": "imogi_finance.product_bundle.validate"},
	"POS Invoice": {
		# PB1 belongs to the outlet that sold, not to the Head Office the shared tax template
		# names - see pos_cost_center.py
		"validate": [
			"imogi_finance.pos_cost_center.set_tax_cost_center",
			# the grid is a cache -- a till left open since yesterday still holds the card -- so a
			# promo outside its dates is stopped here rather than only by not being on the menu
			"imogi_finance.product_bundle.check_sale",
		],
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
			# first: the form's PPh preview row is cleared, so ERPNext's engine is the only thing that writes one
			"imogi_finance.imogi_finance.doctype.expense_request.expense_request.clear_withholding_rows",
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
			"imogi_finance.uom_guard.validate",
		],
		"before_update_after_submit": "imogi_finance.tax_invoice_check.validate",
		"before_submit": "imogi_finance.tax_invoice_check.before_submit",
		"on_submit": "imogi_finance.imogi_finance.doctype.expense_request.expense_request.update_from_invoice",
		"on_cancel": [
			"imogi_finance.imogi_finance.doctype.expense_request.expense_request.update_from_invoice",
			"imogi_finance.tax_invoice_check.sync_upload",
		],
	},
	"Sales Invoice": {
		"on_cancel": [
			"imogi_finance.tax_invoice_check.sync_upload",
			"imogi_finance.pos_bom_stock.reverse_bom_stock",
			"imogi_finance.pos_discount.cancel_discount_journal",
		],
		"on_update": "imogi_finance.tax_invoice_check.sync_upload",
		"on_update_after_submit": "imogi_finance.tax_invoice_check.sync_upload",
		"after_delete": "imogi_finance.tax_invoice_check.sync_upload",
		"validate": "imogi_finance.tax_invoice_check.validate",
		"before_update_after_submit": "imogi_finance.tax_invoice_check.validate",
		"before_submit": "imogi_finance.tax_invoice_check.before_submit",
		# a BOM-based line (products_maintain_stock is off for these - product_import.py)
		# has nothing of its own for update_stock to move; this moves its raw materials
		# instead, see pos_bom_stock.py
		"on_submit": "imogi_finance.pos_bom_stock.deduct_bom_stock",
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
		# a unit with no conversion is read as the stock unit and silently wrecks the quantity
		# (uom_guard.py)
		"validate": "imogi_finance.uom_guard.validate",
		"before_submit": "imogi_finance.purchase_approval.start",
		"on_cancel": "imogi_finance.purchase_approval.cancel",
	},
	"Purchase Receipt": {
		"validate": [
			"imogi_finance.uom_guard.validate",
			"imogi_finance.purchase_approval.check_purchase_order",
		],
	},
	# same guard where stock moves on its own, and where a purchase is first asked for
	"Material Request": {"validate": "imogi_finance.uom_guard.validate"},
	"Stock Entry": {"validate": "imogi_finance.uom_guard.validate"},
	# a payment voucher's Journal Entry cancelled on its own: the voucher back to Approved
	"Journal Entry": {
		# a Bank Entry journal waits for its approvers as a draft and is submitted once they have approved it
		# (bank_entry_approval.py): its submit is what posts the General Ledger
		"validate": "imogi_finance.bank_entry_approval.start",
		"on_update": "imogi_finance.bank_entry_approval.notify",
		# a cash / bank account's closed day (Cash Bank Daily Report): nothing posted or cancelled on it
		"before_submit": [
			"imogi_finance.cash_bank.check_closed_day",
			"imogi_finance.bank_entry_approval.check",
		],
		"before_cancel": "imogi_finance.cash_bank.check_closed_day",
		"on_cancel": [
			"imogi_finance.bank_entry_approval.cancel",
			"imogi_finance.imogi_finance.doctype.administrative_payment_voucher.administrative_payment_voucher.journal_entry_cancelled",
			"imogi_finance.imogi_finance.doctype.internal_charge.internal_charge.journal_entry_cancelled",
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
		],
		"on_cancel": [
			"imogi_finance.imogi_finance.doctype.expense_request.expense_request.update_from_payment",
			"imogi_finance.customer_receipt.on_payment_change",
			"imogi_finance.transfer_application.on_payment_change",
		],
	},
	# a statement's withdrawal matched with a Transfer Application's payment (Transfer Application Settings)
	"Bank Transaction": {"on_submit": "imogi_finance.transfer_application.match_bank_transaction"},
}


# Reset Data Testing: keep these imogi setup/master doctypes when wiping company transactions
company_data_to_be_ignored = ["Approval Setting", "Tax Profile", "Budget Plan"]
