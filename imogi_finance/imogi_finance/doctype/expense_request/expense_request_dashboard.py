from frappe import _


def get_data():
	"""Connections tab: the Purchase Invoice made from the request and its payments (Payment Entry.expense_request,
	set from the invoice paid)."""
	return {
		"fieldname": "expense_request",
		"transactions": [
			{"label": _("Invoicing"), "items": ["Purchase Invoice"]},
			{"label": _("Payment"), "items": ["Payment Entry"]},
		],
	}
