# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

MAX_LENGTH = 24


class ExpenseDescription(Document):
	"""What an Expense Request line is for, picked from a list (as a budget request's reason): short, so it reads
	whole in the request's items."""

	def validate(self):
		self.description = (self.description or "").strip()
		if len(self.description) > MAX_LENGTH:
			frappe.throw(_("Description: {0} characters at most ({1} given).").format(MAX_LENGTH, len(self.description)))
