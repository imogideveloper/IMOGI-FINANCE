import frappe


def execute():
	"""The Tax Payment Batch list without its comment count (room for its columns: auto_trust's CSS), made only
	when it has no List View Settings yet, so a user's own are kept."""
	if frappe.db.exists("List View Settings", "Tax Payment Batch"):
		return
	frappe.get_doc({"doctype": "List View Settings", "name": "Tax Payment Batch", "disable_comment_count": 1}).insert(ignore_permissions=True)
