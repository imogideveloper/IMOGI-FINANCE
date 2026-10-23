from frappe import _


def get_data():
	"""Connections tab: the documents the tax invoice is on (Tax Invoice No)."""
	return {
		"fieldname": "tax_invoice",
		"transactions": [
			{"label": _("Purchase"), "items": ["Expense Request", "Purchase Invoice"]},
			{"label": _("Sales"), "items": ["Sales Invoice"]},
		],
	}
