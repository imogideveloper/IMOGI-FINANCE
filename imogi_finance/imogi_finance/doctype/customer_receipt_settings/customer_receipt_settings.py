# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class CustomerReceiptSettings(Document):
	def validate(self):
		seen = set()
		for row in self.branches:
			if row.cost_center in seen:
				frappe.throw(frappe._("Row {0}: {1} is listed twice.").format(row.idx, frappe.bold(row.cost_center)))
			seen.add(row.cost_center)
