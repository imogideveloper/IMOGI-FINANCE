import frappe


def execute():
	"""A Purchase Invoice's deferred months booked by a Journal Entry each (submitted), as a Payment Voucher's: each
	month a document of its own, to open from the schedule (ERPNext's own option, off by default)."""
	frappe.db.set_single_value("Accounts Settings", "book_deferred_entries_via_journal_entry", 1)
	frappe.db.set_single_value("Accounts Settings", "submit_journal_entries", 1)
