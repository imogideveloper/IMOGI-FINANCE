# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""The VAT registers (PPN Masukan / Keluaran) of a company's month, from the ledger: every posting to its Tax
Profile's PPN account, one row per document, with the tax invoice (Faktur Pajak) of an invoice and its check.
From the ledger, so the registers add up to what the month's Tax Period Closing nets (a journal moving PPN in
or out is in them too); the tax invoice says whether each amount is backed by a verified Faktur."""

import frappe
from frappe import _
from frappe.utils import flt, fmt_money

from imogi_finance.imogi_finance.doctype.tax_profile.tax_profile import get_tax_profile

# each side: its Tax Profile account, the sign of its balance, its invoice and party
SIDES = {
	"Input": {"account": "ppn_input_account", "sign": 1, "invoice": "Purchase Invoice", "party": "supplier"},
	"Output": {"account": "ppn_output_account", "sign": -1, "invoice": "Sales Invoice", "party": "customer"},
}

# a row's status: its tax invoice verified and matching the invoice; one to look at; or not an invoice
VERIFIED, NEEDS_REVIEW, MISMATCH, NO_FAKTUR, JOURNAL = "Verified", "Needs Review", "Mismatch", "No Tax Invoice", "Journal"


def vat_rows(company, side, from_date, to_date, party=None):
	"""The month's PPN of one side, a row per document (its PPN in the ledger, its tax invoice's DPP and PPN)."""
	conf = SIDES[side]
	account = get_tax_profile(company).get(conf["account"])
	entries = frappe.db.sql(
		"""select voucher_type, voucher_no, posting_date, sum(debit - credit) * %(sign)s as ppn
		from `tabGL Entry`
		where company = %(company)s and account = %(account)s and is_cancelled = 0
			and posting_date between %(from_date)s and %(to_date)s
			-- (a month's netting journal is its closing, not a movement of the month)
			and voucher_no not in (
				select netting_journal from `tabTax Period Closing`
				where company = %(company)s and docstatus = 1 and ifnull(netting_journal, '') != ''
			)
		group by voucher_type, voucher_no, posting_date
		having round(sum(debit - credit), 2) != 0
		order by posting_date, voucher_no""",
		{"company": company, "account": account, "sign": conf["sign"], "from_date": from_date, "to_date": to_date},
		as_dict=True,
	)
	invoice_type = conf["invoice"]
	# a journal line on the account referring to an invoice (a reclass of its PPN): counted as the invoice's
	referred = {
		row.parent: row.reference_name
		for row in frappe.get_all(
			"Journal Entry Account",
			{
				"parent": ["in", [entry.voucher_no for entry in entries if entry.voucher_type == "Journal Entry"] or [""]],
				"account": account,
				"reference_type": invoice_type,
			},
			["parent", "reference_name"],
		)
	}
	merged = {}
	for entry in entries:
		invoice_name = entry.voucher_no if entry.voucher_type == invoice_type else referred.get(entry.voucher_no)
		key = (invoice_type, invoice_name) if invoice_name else (entry.voucher_type, entry.voucher_no)
		if key in merged:
			merged[key].ppn += entry.ppn
			merged[key].journals.append(entry.voucher_no)
			continue
		merged[key] = frappe._dict(entry, voucher_type=key[0], voucher_no=key[1], journals=[] if key[1] == entry.voucher_no else [entry.voucher_no])
	entries = list(merged.values())
	names = [entry.voucher_no for entry in entries if entry.voucher_type == invoice_type]
	invoices = {
		row.name: row
		for row in frappe.get_all(
			invoice_type,
			{"name": ["in", names or [""]]},
			["name", f"{conf['party']} as party", f"{conf['party']}_name as party_name", "base_net_total", "tax_invoice", "tax_invoice_no", "tax_invoice_date",
				"fp_dpp", "fp_harga_jual", "fp_ppn", "fp_npwp", "tax_invoice_status"],
		)
	}
	uploads = dict(
		frappe.get_all(
			"Tax Invoice OCR Upload",
			{"name": ["in", [row.tax_invoice for row in invoices.values() if row.tax_invoice] or [""]]},
			["name", "verification_status"],
			as_list=True,
		)
	)
	remarks = dict(
		frappe.get_all(
			"Journal Entry",
			{"name": ["in", [entry.voucher_no for entry in entries if entry.voucher_type == "Journal Entry"] or [""]]},
			["name", "user_remark"],
			as_list=True,
		)
	)
	rows = []
	for entry in entries:
		invoice = invoices.get(entry.voucher_no) if entry.voucher_type == invoice_type else None
		row = {
			"posting_date": entry.posting_date,
			"voucher_type": entry.voucher_type,
			"voucher_no": entry.voucher_no,
			"ppn": flt(entry.ppn, 2),
			# (journals counted in it: a reclass of its PPN)
			"journals": ", ".join(entry.journals),
		}
		if invoice:
			row.update(
				{
					"party": invoice.party,
					"party_name": invoice.party_name or invoice.party,
					"npwp": invoice.fp_npwp,
					"tax_invoice": invoice.tax_invoice,
					"tax_invoice_no": invoice.tax_invoice_no or invoice.tax_invoice,
					"tax_invoice_date": invoice.tax_invoice_date,
					# the invoice's own DPP (its net total); the tax invoice's value (its Harga Jual, else its DPP: a DPP
					# Nilai Lain is 11/12 of it) and PPN against the invoice's, each difference shown on its column
					"dpp": flt(invoice.base_net_total, 2),
					"faktur_dpp": flt(invoice.fp_harga_jual or invoice.fp_dpp, 2) if invoice.tax_invoice else 0,
					"dpp_difference": flt(flt(invoice.base_net_total) - flt(invoice.fp_harga_jual or invoice.fp_dpp), 2)
					if invoice.tax_invoice and flt(invoice.fp_harga_jual or invoice.fp_dpp)
					else 0,
					"faktur_ppn": flt(invoice.fp_ppn, 2),
					"difference": flt(entry.ppn - flt(invoice.fp_ppn), 2) if invoice.tax_invoice else 0,
				}
			)
			if not invoice.tax_invoice:
				row["status"] = NO_FAKTUR
			elif invoice.tax_invoice_status == "Mismatch":
				row["status"] = MISMATCH
			elif uploads.get(invoice.tax_invoice) == "Verified":
				row["status"] = VERIFIED
			else:
				row["status"] = NEEDS_REVIEW
		else:
			row.update({"status": JOURNAL, "remark": remarks.get(entry.voucher_no) or _(entry.voucher_type)})
		if party and row.get("party") != party:
			continue
		rows.append(row)
	return rows


def summary(rows):
	"""The register's totals: its PPN, how much of it is backed by a verified tax invoice, what to look at."""
	invoices = [row for row in rows if row["status"] != JOURNAL]
	return {
		"ppn": sum(row["ppn"] for row in rows),
		"verified_ppn": sum(row["ppn"] for row in invoices if row["status"] == VERIFIED),
		"invoices": len(invoices),
		"verified": sum(1 for row in invoices if row["status"] == VERIFIED),
		"to_review": sum(1 for row in invoices if row["status"] != VERIFIED),
		"journals": sum(1 for row in rows if row["status"] == JOURNAL),
	}


def report(filters, side):
	"""A VAT register report's columns, rows and summary cards."""
	filters = frappe._dict(filters or {})
	if not (filters.company and filters.from_date and filters.to_date):
		return [], []
	conf = SIDES[side]
	rows = vat_rows(filters.company, side, filters.from_date, filters.to_date, filters.party)
	if filters.status == "Verified":
		rows = [row for row in rows if row["status"] == VERIFIED]
	elif filters.status == "To Review":
		rows = [row for row in rows if row["status"] not in (VERIFIED, JOURNAL)]
	totals = summary(rows)
	party_label = _("Supplier") if side == "Input" else _("Customer")
	# (one screen wide: the tax invoice's date, the party's NPWP and the faktur's DPP / PPN / differences on hover)
	columns = [
		{"label": _("Date"), "fieldname": "posting_date", "fieldtype": "Date", "width": 100},
		{"label": _("Voucher Type"), "fieldname": "voucher_type", "fieldtype": "Data", "hidden": 1},
		{"label": _("Voucher"), "fieldname": "voucher_no", "fieldtype": "Dynamic Link", "options": "voucher_type", "width": 160},
		{"label": party_label, "fieldname": "party", "fieldtype": "Link", "options": "Supplier" if side == "Input" else "Customer", "width": 172, "align": "left"},
		{"label": _("Tax Invoice No"), "fieldname": "tax_invoice_no", "fieldtype": "Data", "width": 164, "align": "left"},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 132},
		{"label": _("DPP"), "fieldname": "dpp", "fieldtype": "Currency", "width": 100},
		{"label": _("PPN"), "fieldname": "ppn", "fieldtype": "Currency", "width": 100},
	]
	currency = frappe.get_cached_value("Company", filters.company, "default_currency")
	cards = [
		# (whole rupiah, as the table)
		{"value": fmt_money(totals["ppn"], precision=0, currency=currency), "label": _("PPN {0}").format(_("Masukan") if side == "Input" else _("Keluaran")), "datatype": "Data", "indicator": "Blue"},
		# (the PPN backed by a verified tax invoice)
		{"value": fmt_money(totals["verified_ppn"], precision=0, currency=currency), "label": _("Verified"), "datatype": "Data", "indicator": "Green"},
		# (a journal moving PPN counted beside the invoices: in the total, without a tax invoice)
		{
			"value": _("{0} + {1} journal").format(totals["invoices"], totals["journals"]) if totals["journals"] else totals["invoices"],
			"label": _("Invoices"),
			"datatype": "Data",
		},
		{
			"value": totals["to_review"],
			"label": _("To Review"),
			"datatype": "Int",
			"indicator": "Red" if totals["to_review"] else "Green",
		},
	]
	return columns, rows, None, None, cards
