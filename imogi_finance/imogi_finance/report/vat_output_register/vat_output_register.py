# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

from imogi_finance.tax_register import report


def execute(filters=None):
	"""PPN Keluaran of the month from the ledger, a row per document with its tax invoice (tax_register)."""
	return report(filters, "Output")
