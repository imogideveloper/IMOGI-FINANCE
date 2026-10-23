import frappe


def execute():
	"""The Payment Voucher list without its comment count (room for its columns: auto_trust's CSS), made only when
	it has no List View Settings yet, so a user's own are kept."""
	if frappe.db.exists("List View Settings", "Administrative Payment Voucher"):
		return
	frappe.get_doc({"doctype": "List View Settings", "name": "Administrative Payment Voucher", "disable_comment_count": 1}).insert(ignore_permissions=True)
