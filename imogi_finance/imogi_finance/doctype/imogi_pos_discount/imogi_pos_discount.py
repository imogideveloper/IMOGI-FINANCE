# Copyright (c) 2026, Imogi and contributors

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class IMOGIPOSDiscount(Document):
	def validate(self):
		self.title = (self.title or "").strip()
		# the cashier sees this as "Karyawan - 30%"; a rate outside 0-100 is not a discount
		if flt(self.discount_percentage) <= 0 or flt(self.discount_percentage) > 100:
			frappe.throw(_("Diskon harus di antara 0 dan 100 persen."))

		seen = set()
		for row in self.pos_profiles:
			if row.pos_profile in seen:
				frappe.throw(_("POS Profile {0} ditulis dua kali.").format(row.pos_profile))
			seen.add(row.pos_profile)
