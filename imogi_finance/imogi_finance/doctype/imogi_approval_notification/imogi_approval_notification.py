# Copyright (c) 2026, Imogi and contributors

import frappe
from frappe import _
from frappe.model.document import Document

from imogi_finance.approval_email import DEFAULT_MESSAGE, DEFAULT_SUBJECT


class IMOGIApprovalNotification(Document):
	def validate(self):
		# an empty template is not a blank email: it falls back to the built-in wording, and the
		# form should show what will actually be sent
		if not (self.subject or "").strip():
			self.subject = DEFAULT_SUBJECT
		if not (self.message or "").strip():
			self.message = DEFAULT_MESSAGE

		if self.enabled and self.sender:
			outgoing = frappe.db.get_value("Email Account", self.sender, "enable_outgoing")
			if not outgoing:
				frappe.throw(
					_("Email Account {0} belum diaktifkan untuk kirim (Enable Outgoing).").format(
						frappe.bold(self.sender)
					)
				)
