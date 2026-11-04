# Copyright (c) 2026, Imogi and contributors
"""POS taxes follow the outlet that sold, not the tax template.

`Sales Taxes and Charges.cost_center` is a column on the template row, and the template is shared:
one "PB 1 JAWA BARAT" serves every outlet in the province. Its row is filled in with
`HO - HEAD OFFICE`, so every PB1 posting from every till landed on Head Office -- while the
invoice, its items and its COGS all carried the outlet's own cost centre. The branch report then
showed the sale in one place and the tax it generated in another.

The template cannot fix this: one row cannot name six outlets. The field's own default is
`:Company`, and this company has no default cost centre, so leaving it blank only moves the
problem to "no cost centre at all".

So the row is pointed at the document's cost centre instead -- which on a POS Invoice is the POS
Profile's, i.e. the outlet that rang the sale. The consolidated Sales Invoice inherits it: the
merge log groups taxes by account and cost centre and copies the row across.
"""

from __future__ import annotations

import frappe


def set_tax_cost_center(doc, method=None):
	"""Every tax row takes the document's cost centre."""
	center = doc.get("cost_center")
	if not center and doc.get("pos_profile"):
		center = frappe.db.get_value("POS Profile", doc.pos_profile, "cost_center")
	if not center:
		return

	for tax in doc.get("taxes") or []:
		# the value on the row came from a shared template and was never chosen for this sale
		if tax.cost_center != center:
			tax.cost_center = center
