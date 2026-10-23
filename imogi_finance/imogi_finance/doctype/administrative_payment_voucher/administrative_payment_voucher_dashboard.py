from frappe import _


def get_data():
	"""Connections tab: the Journal Entry the voucher was posted with."""
	return {
		"fieldname": "administrative_payment_voucher",
		"transactions": [{"label": _("Accounting"), "items": ["Journal Entry"]}],
	}
