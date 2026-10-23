import re

import frappe


def execute():
	"""Expense Request, Tax Payment Batch and Internal Charge numbered by a counter each (ER-2026-, TXP-2026-, ICH-2026-):
	their format names had shared one (a format's {#####} counts under no prefix). Each counter set to its last
	number, so the next follows it."""
	for doctype, prefix in (("Expense Request", "ER-"), ("Tax Payment Batch", "TXP-"), ("Internal Charge", "ICH-")):
		if not frappe.db.table_exists(doctype):
			continue
		last = {}
		for name in frappe.get_all(doctype, pluck="name"):
			match = re.fullmatch(rf"({re.escape(prefix)}\d{{4}}-)(\d+)(-\d+)?", name)
			if match:
				last[match.group(1)] = max(last.get(match.group(1), 0), int(match.group(2)))
		for key, number in last.items():
			current = frappe.db.get_value("Series", key, "current", order_by="name")
			if current is None:
				frappe.db.sql("insert into `tabSeries` (name, current) values (%s, %s)", (key, number))
			elif int(current) < number:
				frappe.db.sql("update `tabSeries` set current = %s where name = %s", (number, key))
