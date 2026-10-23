import frappe


def execute():
	"""The Cash Bank Daily Report list without its comment count (room for its columns: auto_trust's CSS), made only
	when it has no List View Settings yet, so a user's own are kept."""
	if frappe.db.exists("List View Settings", "Cash Bank Daily Report"):
		return
	frappe.get_doc({"doctype": "List View Settings", "name": "Cash Bank Daily Report", "disable_comment_count": 1}).insert(ignore_permissions=True)
