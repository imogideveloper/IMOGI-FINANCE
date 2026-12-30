# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class AccrualSettings(Document):
	"""Accrual Management of a company (accrual.py): on or off, whether bills are matched and accruals released, and how far a bill
	may be from its accrual before an Accounts Manager has to submit it."""
