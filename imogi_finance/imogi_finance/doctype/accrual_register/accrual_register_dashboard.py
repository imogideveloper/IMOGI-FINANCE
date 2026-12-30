from frappe import _


def get_data():
	return {
		"fieldname": "accrual_register",
		"internal_links": {"Journal Entry": "journal_entry"},
		"transactions": [{"label": _("Recognition"), "items": ["Journal Entry"]}, {"label": _("Settlement"), "items": ["Accrual Release Request", "Accrual Allocation"]}],
	}
