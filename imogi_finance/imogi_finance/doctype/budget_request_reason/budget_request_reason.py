# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

MAX_LENGTH = 22


class BudgetRequestReason(Document):
	"""A reason an Additional Budget / Budget Reclass Request is made, picked from a list (as a Payment Voucher's):
	short, so it reads whole as the request's subject (Outstanding Approvals); the request's own words in its
	Details."""

	def validate(self):
		self.reason = (self.reason or "").strip()
		if len(self.reason) > MAX_LENGTH:
			frappe.throw(_("Reason: {0} characters at most ({1} given).").format(MAX_LENGTH, len(self.reason)))
