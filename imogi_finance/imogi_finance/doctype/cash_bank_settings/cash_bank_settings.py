# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class CashBankSettings(Document):
	"""Who signs each cash / bank account's daily report (Cash Bank Daily Report): who approves it (it waits for
	them) and who acknowledges it (on its print); an account not here closes on submit."""

	def validate(self):
		seen = set()
		for row in self.signers:
			if row.account in seen:
				frappe.throw(_("Row {0}: {1} is in the table already.").format(row.idx, frappe.bold(row.account)))
			seen.add(row.account)
			account_type, is_group = frappe.get_cached_value("Account", row.account, ["account_type", "is_group"])
			if is_group or account_type not in ("Bank", "Cash"):
				frappe.throw(_("Row {0}: {1} is not a cash or bank account.").format(row.idx, frappe.bold(row.account)))
