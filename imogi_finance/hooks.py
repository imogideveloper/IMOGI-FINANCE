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
# the desk-wide theme (ported from Auto Trust's design, trimmed to what this app owns: no Sales/Purchase
# Order, Item, RFQ etc. styling, no Reset Data button) - served as it is, no build
app_include_css = "/assets/imogi_finance/css/imogi_finance.bundle.css"
# the sidebar's sections closed on opening (public/js/imogi_sidebar.js, served as it is: no build)
# the budget requests turned off (Budget Control Settings): their menus hidden (imogi_sidebar.js)
extend_bootinfo = "imogi_finance.imogi_finance.doctype.budget_control_settings.budget_control_settings.boot"
app_include_js = [
	"/assets/imogi_finance/js/imogi_sidebar.js",
	"/assets/imogi_finance/js/budget_names.js",
	"/assets/imogi_finance/js/budget_variance.js",
	"/assets/imogi_finance/js/tax_withholding.js",
	# generic desk UX polish (list views, reports, form chrome), served as-is: no build
	"/assets/imogi_finance/js/list_view_columns.js",
	"/assets/imogi_finance/js/list_avatar.js",
	"/assets/imogi_finance/js/list_filter_fit.js",
	"/assets/imogi_finance/js/list_quick_filters.js",
	"/assets/imogi_finance/js/list_transient_filters.js",
	"/assets/imogi_finance/js/report_chart_toggle.js",
	"/assets/imogi_finance/js/report_fit_width.js",
	"/assets/imogi_finance/js/report_view_fit.js",
	"/assets/imogi_finance/js/report_filter_layout.js",
	"/assets/imogi_finance/js/desktop_type_to_search.js",
	"/assets/imogi_finance/js/form_sidebar_menu.js",
	"/assets/imogi_finance/js/form_header.js",
	"/assets/imogi_finance/js/form_title_room.js",
	"/assets/imogi_finance/js/form_tabs_overflow.js",
	"/assets/imogi_finance/js/image_view_cards.js",
	"/assets/imogi_finance/js/form_utils.js",
	"/assets/imogi_finance/js/form_smart_buttons.js",
	"/assets/imogi_finance/js/data_exporter_fluent.js",
	"/assets/imogi_finance/js/print_format_by_doc.js",
	"/assets/imogi_finance/js/mobile_sidebar.js",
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
	"Budget": ["public/js/budget_control_matrix.js", "public/js/budget.js"],
	"Budget Plan": "public/js/budget_control_matrix.js",
	"Budget Control Settings": "public/js/budget_control_matrix.js",
	"Additional Budget Request": ["public/js/budget_request.js", "public/js/approval_steps.js"],
	"Budget Reclass Request": ["public/js/budget_request.js", "public/js/approval_steps.js"],
	"Purchase Invoice": ["public/js/document_view.js", "public/js/tax_invoice_tab.js", "public/js/purchase_invoice.js", "public/js/deferred_expense.js", "public/js/imf_layout.js"],
	"Sales Invoice": ["public/js/tax_invoice_tab.js", "public/js/customer_receipt_button.js"],
	"Sales Order": "public/js/customer_receipt_button.js",
	"Request for Quotation": ["public/js/tax_invoice_tab.js", "public/js/approval_steps.js", "public/js/purchase_approval.js"],
	"Purchase Order": ["public/js/approval_steps.js", "public/js/purchase_approval.js"],
}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# ERPNext's Budget list as Budget Control shows it; the Bank Transaction / Bank Statement Import lists as Cash & Bank's
doctype_list_js = {"Budget": "public/js/budget_list.js", "Bank Account": "public/js/bank_account_list.js", "Bank Transaction": "public/js/bank_transaction_list.js", "Bank Statement Import": "public/js/bank_statement_import_list.js"}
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
# the Bank Reconciliation Tool's transactions and proposed vouchers with the party's name
override_whitelisted_methods = {
	"erpnext.accounts.doctype.bank_reconciliation_tool.bank_reconciliation_tool.get_bank_transactions": "imogi_finance.bank_reconciliation.get_bank_transactions",
	"erpnext.accounts.doctype.bank_reconciliation_tool.bank_reconciliation_tool.get_linked_payments": "imogi_finance.bank_reconciliation.get_linked_payments",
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
		"on_cancel": "imogi_finance.tax_invoice_check.sync_upload",
		"on_update": "imogi_finance.tax_invoice_check.sync_upload",
		"on_update_after_submit": "imogi_finance.tax_invoice_check.sync_upload",
		"after_delete": "imogi_finance.tax_invoice_check.sync_upload",
		"validate": "imogi_finance.tax_invoice_check.validate",
		"before_update_after_submit": "imogi_finance.tax_invoice_check.validate",
		"before_submit": "imogi_finance.tax_invoice_check.before_submit",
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
