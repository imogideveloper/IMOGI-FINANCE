# Copyright (c) 2026, Imogi and contributors
"""Stock opname from a counting sheet: one file, one branch, one Stock Reconciliation.

The sheet is the one the outlets already fill in by hand -- a name, a number, a unit and
a note:

	NAMA PRODUK        | JUMLAH | SATUAN | KETERANGAN
	AQUA GALON         |  10000 | ML     |
	GULA PASIR GULAKU  |  4,800 | GRAM   |
	CONE ICE CREAM     |      - | PCS    |

Nothing in it identifies an item the way ERPNext does, so the work here is almost all
matching and refusing: a name is resolved to an Item, the unit on the paper is checked
against the item's stock UOM, and anything that cannot be resolved with certainty is
reported rather than guessed at. A stock opname rewrites the books; a row imported into
the wrong item is worse than a row left out.

Two deliberate omissions:

- **The rate is resolved, not invented.** Each row carries the rate ERPNext would have
  found itself -- current stock valuation, else a buying Item Price, else Item.valuation_rate
  -- so an opname never silently revalues anything. It has to be written rather than left
  out: `valuation_rate` is a Currency field and a new row defaults to 0.0, not to None, and
  Stock Reconciliation reads an explicit zero as "revalue this item to nothing". preview()
  runs the same chain read-only, and reports the rows where it comes up empty, because those
  are the ones ERPNext refuses at submit.
- **No item is created.** A counting sheet carries no price, group or UOM policy, and an
  item invented from one would be wrong in all three. Unmatched names are reported; the
  Produk & Resep tab is where items are made.

The same sheet serves both jobs ERPNext files under one doctype: **Opening Stock**, the balance
a warehouse starts with, and **Stock Reconciliation**, a later recount. Only `purpose` differs --
and with it the difference account, which for an opening balance must be a Balance Sheet account
because there is no earlier valuation for the difference to be a gain or a loss against.

The document is left as a **draft** unless asked otherwise, so a human sees the quantity
differences before any ledger moves.
"""

from __future__ import annotations

import csv
import io
import re

import frappe
from frappe import _
from frappe.utils import cint, flt, nowdate, nowtime

# What a column may be called. The sheets come from different outlets and nobody agrees on
# a spelling, so every heading is matched against these rather than by position.
HEADER_ALIASES = {
	"name": ("NAMA PRODUK", "NAMA BARANG", "NAMA ITEM", "ITEM NAME", "PRODUK", "BARANG", "ITEM", "NAMA"),
	"code": ("KODE ITEM", "ITEM CODE", "KODE BARANG", "KODE", "SKU"),
	"qty": ("JUMLAH", "QTY", "QUANTITY", "STOK", "STOCK", "JML", "JUMLAH FISIK", "FISIK"),
	"uom": ("SATUAN", "UOM", "UNIT"),
	"note": ("KETERANGAN", "CATATAN", "NOTE", "NOTES", "REMARKS"),
}

# A cell that means "counted, and there is none" -- Excel writes a dash for an accounting zero.
BLANK_MARKS = {"", "-", "–", "—", "0-", "NIL", "N/A", "NA"}

MAX_PREVIEW_ROWS = 400

# the two roles ERPNext gives the one doctype; the strings are its own, not ours to translate
PURPOSES = ("Stock Reconciliation", "Opening Stock")


# ---------------------------------------------------------------- reading the file


def _sheet_rows(file_url: str) -> list[list]:
	"""Every row of the attachment as a flat list of cells, xlsx or csv."""
	if not file_url:
		frappe.throw(_("Pilih file opname dulu."))

	lowered = file_url.lower()
	if lowered.endswith((".xlsx", ".xlsm")):
		from frappe.utils.xlsxutils import read_xlsx_file_from_attached_file

		return read_xlsx_file_from_attached_file(file_url=file_url) or []

	if lowered.endswith(".xls"):
		frappe.throw(_("Format .xls lama belum didukung. Simpan ulang sebagai .xlsx atau .csv."))

	content = _file_content(file_url)
	text = _decode(content)
	# ; is what Excel writes on an Indonesian locale, , on a US one -- sniff rather than assume
	sample = text[:4096]
	delimiter = ";" if sample.count(";") > sample.count(",") else ","
	return [row for row in csv.reader(io.StringIO(text), delimiter=delimiter)]


def _file_content(file_url: str) -> bytes:
	name = frappe.db.get_value("File", {"file_url": file_url}, "name")
	if not name:
		frappe.throw(_("File {0} tidak ketemu.").format(file_url))
	return frappe.get_doc("File", name).get_content()


def _decode(content) -> str:
	if isinstance(content, str):
		return content
	for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
		try:
			return content.decode(encoding)
		except UnicodeDecodeError:
			continue
	return content.decode("utf-8", "replace")


def _cell(value) -> str:
	if value is None:
		return ""
	return str(value).strip()


def _find_header(rows: list[list]) -> tuple[int, dict]:
	"""The first row that names at least the item column and the quantity column.

	Counting sheets open with a title, a branch, a date -- the header is rarely row 1, so it
	is looked for instead of assumed.
	"""
	for index, row in enumerate(rows[:20]):
		mapping = {}
		for position, cell in enumerate(row):
			heading = _key(_cell(cell))
			if not heading:
				continue
			for field, aliases in HEADER_ALIASES.items():
				if field in mapping:
					continue
				if heading in aliases:
					mapping[field] = position
		if "qty" in mapping and ("name" in mapping or "code" in mapping):
			return index, mapping

	frappe.throw(
		_(
			"Header tidak ketemu. File harus punya kolom nama (NAMA PRODUK / NAMA BARANG) dan kolom jumlah (JUMLAH / QTY)."
		)
	)


def read_sheet(file_url: str) -> list[dict]:
	"""The counting sheet as rows, with the spreadsheet's own row numbers kept.

	The row number is carried all the way into the report: "baris 37" is the only way someone
	can find the line again in the file they uploaded.
	"""
	rows = _sheet_rows(file_url)
	header_index, columns = _find_header(rows)

	def at(row, field):
		position = columns.get(field)
		if position is None or position >= len(row):
			return ""
		return _cell(row[position])

	out = []
	for offset, row in enumerate(rows[header_index + 1 :], start=header_index + 2):
		if not any(_cell(cell) for cell in row):
			continue
		name = at(row, "name")
		code = at(row, "code")
		if not name and not code:
			continue
		qty_raw = at(row, "qty")
		out.append(
			{
				"row_no": offset,
				"name": name,
				"code": code,
				"qty_raw": qty_raw,
				"qty": _qty(qty_raw),
				"uom": at(row, "uom"),
				"note": at(row, "note"),
			}
		)
	return out


# ---------------------------------------------------------------- numbers and names


def _qty(raw: str):
	"""A counted quantity, or None when the cell holds no number at all.

	None and 0 are different answers and must stay different: 0 empties the shelf, None means
	the line was never counted. Which one a dash stands for is the uploader's call (blank_qty).
	"""
	text = (raw or "").strip()
	if text.upper() in BLANK_MARKS:
		return None

	text = text.replace(" ", "").replace(" ", "")
	negative = text.startswith("(") and text.endswith(")")
	if negative:
		text = text[1:-1]
	text = text.lstrip("+")

	if not re.fullmatch(r"-?[\d.,]*\d", text or ""):
		return None

	has_comma = "," in text
	has_dot = "." in text
	if has_comma and has_dot:
		# whichever comes last is the decimal point; the other separates thousands
		if text.rfind(",") > text.rfind("."):
			text = text.replace(".", "").replace(",", ".")
		else:
			text = text.replace(",", "")
	elif has_comma:
		# 4,800 is four thousand eight hundred; 4,8 is four point eight
		text = text.replace(",", "") if re.fullmatch(r"-?\d{1,3}(,\d{3})+", text) else text.replace(",", ".")
	elif has_dot:
		if re.fullmatch(r"-?\d{1,3}(\.\d{3})+", text):
			text = text.replace(".", "")

	try:
		value = float(text)
	except ValueError:
		return None
	return -value if negative else value


def _key(text: str) -> str:
	"""Upper case, single spaces -- the form two spellings of the same name agree on."""
	return re.sub(r"\s+", " ", (text or "").strip()).upper()


def _loose(text: str) -> str:
	"""Letters and digits only.

	Second pass only. It closes the gap between "BUBUK PAPERMINT" on the sheet and
	"BUBUK PAPERMINT -" in the catalogue, and between "DIA. 5,5 CM" and "DIA 5.5 CM",
	without ever matching two different products: anything it drops is punctuation.
	"""
	return re.sub(r"[^A-Z0-9]", "", _key(text))


def _uom_key(text: str) -> str:
	"""GRAM and Gram are the same unit; ML and ml are too."""
	key = _loose(text)
	# the plural and the abbreviation people write by hand for the same thing
	return {"GRAMS": "GRAM", "GR": "GRAM", "PC": "PCS", "PIECES": "PCS", "UNIT": "UNITS"}.get(key, key)


# ---------------------------------------------------------------- matching


def _catalogue() -> dict:
	"""Every item, indexed the three ways a sheet might name one.

	Ambiguous keys are kept as a list rather than overwritten: two items sharing a name is
	exactly the case that must be reported instead of silently resolved to whichever row the
	database returned last.
	"""
	items = frappe.get_all(
		"Item",
		fields=["name", "item_name", "stock_uom", "is_stock_item", "has_variants", "disabled"],
		# the whole catalogue: `limit` is ignored when falsy, `limit_page_length=0` is what means "all"
		limit_page_length=0,
	)
	by_code: dict[str, dict] = {}
	by_name: dict[str, list] = {}
	by_loose: dict[str, list] = {}
	for item in items:
		by_code[_key(item.name)] = item
		by_name.setdefault(_key(item.item_name), []).append(item)
		by_loose.setdefault(_loose(item.item_name), []).append(item)
		# a code is a name too, for sheets that paste the code into the name column
		by_loose.setdefault(_loose(item.name), []).append(item)
	return {"by_code": by_code, "by_name": by_name, "by_loose": by_loose}


def _match(row: dict, catalogue: dict) -> tuple[dict | None, str]:
	"""(item, reason) -- reason is why there is no item, or how it was found."""
	code = _key(row.get("code"))
	if code:
		item = catalogue["by_code"].get(code)
		if item:
			return item, "kode"
		return None, _("Kode {0} tidak ada di katalog").format(row["code"])

	# the name column sometimes holds the code
	as_code = catalogue["by_code"].get(_key(row.get("name")))
	if as_code:
		return as_code, "kode"

	exact = catalogue["by_name"].get(_key(row.get("name"))) or []
	if len(exact) == 1:
		return exact[0], "nama"
	if len(exact) > 1:
		return None, _("Nama dipakai oleh {0} item: {1}").format(
			len(exact), ", ".join(item.name for item in exact[:5])
		)

	loose = catalogue["by_loose"].get(_loose(row.get("name"))) or []
	unique = {item.name: item for item in loose}
	if len(unique) == 1:
		return next(iter(unique.values())), "nama (tanda baca diabaikan)"
	if len(unique) > 1:
		return None, _("Nama cocok ke {0} item: {1}").format(
			len(unique), ", ".join(list(unique)[:5])
		)

	return None, _("Item dengan nama ini belum ada")


# ---------------------------------------------------------------- the plan


def _resolve_rate(item_code: str, current_rate: float) -> float:
	"""The rate Stock Reconciliation would land on, resolved the same way it does.

	Same order as the document's own validate_data(): what the stock is worth now, else a
	buying price in the company currency, else the rate on the Item.
	"""
	if current_rate:
		return flt(current_rate)
	currency = frappe.db.get_default("currency")
	buying = frappe.db.get_value(
		"Item Price", {"item_code": item_code, "buying": 1, "currency": currency}, "price_list_rate"
	)
	if buying:
		return flt(buying)
	return flt(frappe.db.get_value("Item", item_code, "valuation_rate"))


def build_plan(
	file_url: str,
	warehouse: str,
	posting_date: str | None = None,
	posting_time: str | None = None,
	blank_qty: str = "skip",
	ignore_uom: int = 0,
) -> dict:
	"""Every sheet row sorted into: will be imported, will be skipped, cannot be imported."""
	from erpnext.stock.utils import get_stock_balance

	if not warehouse:
		frappe.throw(_("Pilih gudang (atau cabang) dulu."))
	if not frappe.db.exists("Warehouse", warehouse):
		frappe.throw(_("Gudang {0} tidak ada.").format(warehouse))

	posting_date = posting_date or nowdate()
	posting_time = posting_time or nowtime()

	rows = read_sheet(file_url)
	catalogue = _catalogue()

	lines: list[dict] = []
	skipped: list[dict] = []
	blocked: list[dict] = []
	seen: dict[str, int] = {}

	for row in rows:
		entry = {
			"row_no": row["row_no"],
			"name": row["name"] or row["code"],
			"uom": row["uom"],
			"note": row["note"],
			"qty_raw": row["qty_raw"],
		}

		item, reason = _match(row, catalogue)
		if not item:
			blocked.append({**entry, "problem": reason})
			continue

		entry["item_code"] = item.name
		entry["item_name"] = item.item_name
		entry["stock_uom"] = item.stock_uom

		if item.disabled:
			blocked.append({**entry, "problem": _("Item dinonaktifkan")})
			continue
		if item.has_variants:
			blocked.append({**entry, "problem": _("Item template -- opname harus per varian")})
			continue
		if not item.is_stock_item:
			blocked.append({**entry, "problem": _("Bukan item stok, tidak punya saldo gudang")})
			continue

		if item.name in seen:
			blocked.append(
				{**entry, "problem": _("Item yang sama sudah di baris {0}").format(seen[item.name])}
			)
			continue
		seen[item.name] = row["row_no"]

		qty = row["qty"]
		if qty is None:
			if blank_qty == "zero":
				qty = 0.0
			else:
				skipped.append({**entry, "problem": _("Tidak ada angka -- dilewati")})
				continue
		if qty < 0:
			blocked.append({**entry, "problem": _("Jumlah negatif")})
			continue

		if row["uom"] and _uom_key(row["uom"]) != _uom_key(item.stock_uom):
			problem = _("Satuan di sheet {0}, satuan stok {1}").format(row["uom"], item.stock_uom)
			if not cint(ignore_uom):
				blocked.append({**entry, "problem": problem})
				continue
			entry["warning"] = problem

		current_qty, current_rate = get_stock_balance(
			item.name, warehouse, posting_date, posting_time, with_valuation_rate=True
		)
		entry["qty"] = flt(qty)
		entry["current_qty"] = flt(current_qty)
		entry["difference"] = flt(qty) - flt(current_qty)
		entry["rate"] = _resolve_rate(item.name, current_rate)

		if entry["qty"] and not entry["rate"]:
			# Stock Reconciliation refuses this at submit; saying so now costs nothing
			blocked.append(
				{**entry, "problem": _("Belum ada harga (valuation rate) -- isi dulu di master Item")}
			)
			continue

		if not entry["difference"]:
			skipped.append({**entry, "problem": _("Sama dengan stok sistem -- tidak diubah")})
			continue

		lines.append(entry)

	return {
		"warehouse": warehouse,
		"posting_date": posting_date,
		"posting_time": posting_time,
		"rows_in_sheet": len(rows),
		"lines": lines,
		"skipped": skipped,
		"blocked": blocked,
		"summary": {
			"rows": len(rows),
			"to_import": len(lines),
			"naik": sum(1 for line in lines if line["difference"] > 0),
			"turun": sum(1 for line in lines if line["difference"] < 0),
			"skipped": len(skipped),
			"blocked": len(blocked),
		},
	}


# ---------------------------------------------------------------- whitelisted


def _guard():
	frappe.only_for(["System Manager", "Stock Manager", "Stock User"])


@frappe.whitelist()
def warehouse_for_branch(branch: str) -> dict:
	"""The warehouse a branch sells out of, read from its POS Profile.

	Branch itself holds no warehouse (it is just a name), so the POS Profile is the only place
	the two are tied together. A branch without one simply gets no answer and the warehouse is
	picked by hand -- guessing from a name prefix would be a coin toss.
	"""
	_guard()
	if not branch:
		return {}
	if not frappe.db.has_column("POS Profile", "imogi_branch"):
		return {}
	profile = frappe.db.get_value(
		"POS Profile",
		{"imogi_branch": branch, "disabled": 0},
		["name", "warehouse", "company", "cost_center"],
		as_dict=True,
	)
	if not profile or not profile.warehouse:
		return {}
	return {
		"warehouse": profile.warehouse,
		"company": profile.company,
		"cost_center": profile.cost_center,
		"pos_profile": profile.name,
		"expense_account": frappe.db.get_value("Company", profile.company, "stock_adjustment_account"),
	}


def has_stock_ledger() -> bool:
	"""Whether any stock has ever moved on this site."""
	return bool(frappe.db.sql("select name from `tabStock Ledger Entry` limit 1"))


def _difference_account_problem(
	company: str, expense_account: str | None, purpose: str
) -> str | None:
	"""The reason ERPNext would refuse this difference account, or None.

	Two ways to land on the opening-balance rule: ask for it (purpose "Opening Stock"), or be the
	very first stock movement in the database -- ERPNext treats that as an opening balance whatever
	the purpose says. Either way there is no earlier valuation for the difference to be a gain or a
	loss against, so it insists on an Asset/Liability/Equity account. The company default (Stock
	Adjustment) is Profit and Loss, so a fresh site hits this on its first import and on none after.

	Returned rather than thrown so preview() can show it while the form is still open; run_opname()
	is what turns it into an error.
	"""
	import erpnext

	if not cint(erpnext.is_perpetual_inventory_enabled(company)):
		return None

	account = expense_account or frappe.db.get_value("Company", company, "stock_adjustment_account")
	if not account:
		return _("Company {0} belum punya Stock Adjustment Account.").format(company)

	if purpose != "Opening Stock" and has_stock_ledger():
		return None
	if frappe.db.get_value("Account", account, "report_type") != "Profit and Loss":
		return None

	why = (
		_("Purpose-nya Opening Stock")
		if purpose == "Opening Stock"
		else _("Ini entri stok pertama di database, jadi ERPNext menganggapnya saldo awal")
	)
	return _(
		"{0}: Akun Selisih harus tipe Neraca (Asset/Liability/Equity), bukan {1}. "
		"Pilih akun saldo awal di field Akun Selisih."
	).format(why, frappe.bold(account))


def _check_difference_account(company: str, expense_account: str | None, purpose: str) -> None:
	problem = _difference_account_problem(company, expense_account, purpose)
	if problem:
		frappe.throw(problem, title=_("Akun Selisih Tidak Cocok"))


@frappe.whitelist()
def form_defaults(company: str | None = None) -> dict:
	"""What the form should open with.

	A database with no stock ledger at all is being opened, not recounted, so Opening Stock is the
	honest default there -- shown in the field, not applied behind the form.
	"""
	_guard()
	company = company or frappe.defaults.get_user_default("Company")
	opening = not has_stock_ledger()
	purpose = "Opening Stock" if opening else "Stock Reconciliation"

	account = None
	if company:
		from erpnext.stock.doctype.stock_reconciliation.stock_reconciliation import (
			get_difference_account,
		)

		# ERPNext's own choice: Stock Adjustment for a recount, a Temporary-type account for an
		# opening. It answers None when the chart has no Temporary account, and then the field is
		# left for the user rather than filled with a guess.
		account = get_difference_account(purpose, company)

	return {
		"has_ledger": int(not opening),
		"purpose": purpose,
		"expense_account": account,
	}


@frappe.whitelist()
def preview(
	file_url: str,
	warehouse: str,
	posting_date: str | None = None,
	posting_time: str | None = None,
	blank_qty: str = "skip",
	ignore_uom: int = 0,
	purpose: str = "Stock Reconciliation",
	company: str | None = None,
	expense_account: str | None = None,
) -> dict:
	"""What the import would do. Writes nothing."""
	_guard()
	plan = build_plan(file_url, warehouse, posting_date, posting_time, blank_qty, ignore_uom)
	plan["purpose"] = purpose
	plan["account_note"] = _difference_account_problem(
		company or frappe.db.get_value("Warehouse", warehouse, "company"), expense_account, purpose
	)
	plan["lines"] = plan["lines"][:MAX_PREVIEW_ROWS]
	plan["skipped"] = plan["skipped"][:MAX_PREVIEW_ROWS]
	plan["blocked"] = plan["blocked"][:MAX_PREVIEW_ROWS]
	plan["dry_run"] = 1
	return plan


@frappe.whitelist()
def run_opname(
	file_url: str,
	warehouse: str,
	company: str | None = None,
	posting_date: str | None = None,
	posting_time: str | None = None,
	blank_qty: str = "skip",
	ignore_uom: int = 0,
	submit: int = 0,
	expense_account: str | None = None,
	cost_center: str | None = None,
	purpose: str = "Stock Reconciliation",
) -> dict:
	"""Create one Stock Reconciliation for the counted rows.

	Rows that cannot be imported do not stop the ones that can: the document is built from
	what resolved, and everything left out comes back in the report with its sheet row number.
	The exception is an empty result -- a Stock Reconciliation with no lines is not a document
	anybody wants to find later.
	"""
	_guard()
	if purpose not in PURPOSES:
		frappe.throw(_("Purpose harus salah satu dari: {0}").format(", ".join(PURPOSES)))

	plan = build_plan(file_url, warehouse, posting_date, posting_time, blank_qty, ignore_uom)
	plan["purpose"] = purpose
	if not plan["lines"]:
		plan["dry_run"] = 1
		plan["message"] = _("Tidak ada baris yang perlu disesuaikan.")
		return plan

	company = company or frappe.db.get_value("Warehouse", warehouse, "company")
	_check_difference_account(company, expense_account, purpose)

	doc = frappe.new_doc("Stock Reconciliation")
	doc.company = company
	doc.purpose = purpose
	# the count happened at a moment on the floor, not at the moment of upload
	doc.set_posting_time = 1
	doc.posting_date = plan["posting_date"]
	doc.posting_time = plan["posting_time"]
	doc.set_warehouse = warehouse
	if expense_account:
		doc.expense_account = expense_account
	if cost_center:
		doc.cost_center = cost_center

	for line in plan["lines"]:
		doc.append(
			"items",
			{
				"item_code": line["item_code"],
				"warehouse": warehouse,
				"qty": line["qty"],
				# Written, not left out. A new child row's valuation_rate is 0.0, not None, so
				# ERPNext's own "fill in the missing rate" branch never fires for a row built in
				# code -- it only fires for one where the field is genuinely empty. Left alone,
				# every line would read as "this item is now worth nothing".
				"valuation_rate": line["rate"],
			},
		)

	doc.insert(ignore_permissions=False)
	if cint(submit):
		doc.submit()

	plan["dry_run"] = 0
	plan["stock_reconciliation"] = doc.name
	plan["docstatus"] = doc.docstatus
	plan["difference_amount"] = flt(doc.difference_amount)
	# ERPNext drops rows whose count already matched; say so rather than let the numbers differ
	plan["rows_written"] = len(doc.items)
	return plan
