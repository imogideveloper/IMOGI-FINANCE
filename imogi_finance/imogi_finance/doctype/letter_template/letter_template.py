# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class LetterTemplate(Document):
	"""A payment letter's wording (imogi_finance/payment_letter.py): one default per branch (or for no branch)."""

	def validate(self):
		if self.is_default and not self.disabled:
			other = frappe.db.get_value(
				"Letter Template", {"name": ["!=", self.name], "is_default": 1, "disabled": 0, "branch": self.branch or ["is", "not set"]}, "name"
			)
			if other:
				frappe.throw(_("{0} is already the default for {1}: untick it first.").format(frappe.bold(other), self.branch or _("no branch")))
