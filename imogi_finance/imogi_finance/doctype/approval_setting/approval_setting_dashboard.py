from frappe import _


def get_data():
	"""Connections tab: the documents routed by this setting."""
	return {
		"fieldname": "approval_setting",
		"transactions": [
			{"label": _("Expense"), "items": ["Expense Request", "Administrative Payment Voucher"]},
			{"label": _("Purchase"), "items": ["Request for Quotation", "Purchase Order"]},
			{"label": _("Budget"), "items": ["Additional Budget Request", "Budget Reclass Request"]},
		],
	}
