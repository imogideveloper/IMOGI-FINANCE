# Copyright (c) 2026, Imogi and contributors

import json

from frappe.model.document import Document


class IMOGIExportTemplate(Document):
	def validate(self):
		self.template_name = (self.template_name or "").strip()
		try:
			fields = json.loads(self.export_fields or "{}")
		except ValueError:
			fields = {}
		# the list view shows this instead of the JSON, so it has to follow the JSON
		self.field_count = sum(len(values or []) for values in fields.values())
