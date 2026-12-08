# Copyright (c) 2026, Imogi Indonesia and contributors
# For license information, please see license.txt

"""A bank's own statement file, as the bank gives it, read for ERPNext's Bank Statement Import. ERPNext reads a plain
table: one header row, the money in and out in their own columns, a Bank Account column. A bank's export is not one:
KlikBCA Bisnis (BCA) puts the account's details above its table and its totals under it, and one Jumlah column with
"CR" (in) or "DB" (out). Uploaded, such a file is read here (before_validate): the statement checked (the account it
is of is the import's, its lines add up to its own totals), and turned into the plain table the import reads (with the
party's name and the reference taken out of the bank's description), the bank's own file kept attached beside it.

Formats read (read_statement picks by the file's own first line):
- BCA, KlikBCA Bisnis ("Informasi Rekening - Mutasi Rekening"): its account number in the file.
- Permata, PermataNet ("Transaction Date,Value Date,Transaction Code,Transaction Type,Amount,..."): one Amount
  column with its Transaction Type D (out) or C (in), the opening / closing balance and the day's totals under it;
  no account number in the file: the one the file's name starts with ("00701859170 16 oktober 2026 pt aat.csv").
- Mandiri ("AccountNo;Ccy;PostDate;Remarks;AdditionalDesc;Credit Amount;Debit Amount;Close Balance"): separated by
  SEMICOLONS, its account number in every line, separate Credit and Debit columns, a running Close Balance, and no
  totals of its own -- so it is checked against its own balance chain instead."""

import csv
import io
import re
from datetime import datetime

import frappe
from frappe import _
from frappe.utils import flt, fmt_money, getdate

# the table the import reads, column by column (its place in the file: what ERPNext maps by)
COLUMNS = [
	("Tanggal", "date"),
	("Keterangan", "description"),
	("Nama Pihak", "bank_party_name"),
	("No. Referensi", "reference_number"),
	("Kredit", "deposit"),
	("Debet", "withdrawal"),
	("Bank Account", "bank_account"),
]

BCA_TITLE = "Informasi Rekening - Mutasi Rekening"
BCA_HEADER = ["Tanggal Transaksi", "Keterangan", "Cabang", "Jumlah", "Saldo"]
PERMATA_HEADER = ["Transaction Date", "Value Date", "Transaction Code", "Transaction Type", "Amount"]
MANDIRI_HEADER = ["AccountNo", "Ccy", "PostDate", "Remarks", "AdditionalDesc", "Credit Amount", "Debit Amount", "Close Balance"]

# Mandiri writes the month out in full. Which language depends on the channel the export came from, so both are
# read; the two agree on four of the twelve anyway.
MONTHS = {
	"januari": 1, "january": 1, "februari": 2, "february": 2, "maret": 3, "march": 3,
	"april": 4, "mei": 5, "may": 5, "juni": 6, "june": 6, "juli": 7, "july": 7,
	"agustus": 8, "august": 8, "september": 9, "oktober": 10, "october": 10,
	"november": 11, "desember": 12, "december": 12,
}


def column_map():
	"""ERPNext's column_to_field_map for the table: by each column's place."""
	return {str(index): fieldname for index, (_label, fieldname) in enumerate(COLUMNS)}


def before_validate(doc, method=None):
	"""A bank's own file uploaded to the import: checked and turned into the table the import reads."""
	if not doc.import_file or doc.import_file.lower().endswith(".txt"):
		return
	file = frappe.get_doc("File", {"file_url": doc.import_file})
	content = file.get_content()
	if isinstance(content, bytes):
		content = content.decode("utf-8-sig", errors="replace")
	if is_plain_table(content):
		return
	statement = read_statement(content, file.file_name)
	if not statement:
		return
	check_account(doc, statement)
	check_not_imported(doc, statement)
	doc.import_file = write_table(doc, file, statement)
	set_summary(doc, statement)


def validate(doc, method=None):
	"""The table read by its columns' places (after ERPNext's own validate, which maps by the bank's saved mapping)."""
	if not doc.import_file or doc.import_file.lower().endswith(".txt"):
		return
	content = frappe.get_doc("File", {"file_url": doc.import_file}).get_content()
	if isinstance(content, bytes):
		content = content.decode("utf-8-sig", errors="replace")
	if is_plain_table(content):
		doc.template_options = frappe.as_json({"column_to_field_map": column_map()})
		doc.template_warnings = ""


def rows_of(content, delimiter=","):
	return [row for row in csv.reader(io.StringIO(content), delimiter=delimiter) if any(cell.strip() for cell in row)]


def is_plain_table(content):
	rows = rows_of(content)
	return bool(rows) and [cell.strip() for cell in rows[0]][: len(COLUMNS)] == [label for label, _f in COLUMNS]


def is_bca(content):
	rows = rows_of(content)
	return bool(rows) and rows[0][0].strip() == BCA_TITLE and any([c.strip() for c in row][:5] == BCA_HEADER for row in rows)


def read_statement(content, file_name=""):
	"""The bank's statement in the file (None: no format read here): its bank, account number, period, lines (date
	"dd-mm-yyyy", description, party, reference, deposit, withdrawal, balance), its details and totals for the preview,
	checked against its own totals."""
	if is_bca(content):
		return read_bca(content)
	if is_permata(content):
		return read_permata(content, file_name)
	if is_mandiri(content):
		return read_mandiri(content)
	return None


def is_mandiri(content):
	rows = rows_of(content, ";")
	return bool(rows) and [cell.strip() for cell in rows[0]][: len(MANDIRI_HEADER)] == MANDIRI_HEADER


def mandiri_date(text):
	"""Mandiri's "01 November 2026 04:21:40" as dd-mm-yyyy (the time is dropped: a Bank Transaction has a date)."""
	parts = (text or "").split()
	if len(parts) < 3 or not parts[0].isdigit() or parts[1].lower() not in MONTHS or not parts[2].isdigit():
		frappe.throw(
			_("Line dated {0}: the date cannot be read.").format(frappe.bold(text or "-")),
			title=_("Unreadable Statement"),
		)
	return "%02d-%02d-%s" % (int(parts[0]), MONTHS[parts[1].lower()], parts[2])


def mandiri_party(description):
	"""Who a Mandiri line is from / to.

	The only shape the bank writes a name in is the slash one, the name sitting between the sending account and the
	sending bank: "71647890505/DIRNOSAURUS/BSI DR 0000029511812 KR ..." -> DIRNOSAURUS. A fee ("Biaya Adm 16701") or a
	merchant settlement run together with its reference carries no name that can be told apart from the digits around
	it, and guessing one would put a wrong party on a Bank Transaction -- so those get none.
	"""
	match = re.match(r"^\s*\d{6,}/([^/]{2,}?)/", description or "")
	return " ".join(match.group(1).split()) if match else ""


def read_mandiri(content):
	"""The statement of a Mandiri export: its account, period, lines and running balance, checked against itself."""
	rows = rows_of(content, ";")[1:]
	amount = lambda value: flt(str(value or "").replace(",", ""))
	out, account_no = [], ""
	for row in rows:
		cells = [cell.strip() for cell in row] + [""] * len(MANDIRI_HEADER)
		account_no = account_no or re.sub(r"\D", "", cells[0])
		# Remarks and AdditionalDesc are the same text in every file seen so far; the second is kept only when it
		# actually says something the first does not, rather than printing everything twice.
		remarks = " ".join(cells[3].split())
		extra = " ".join(cells[4].split())
		description = remarks if extra in ("", remarks) else f"{remarks} {extra}".strip()
		out.append({
			"date": mandiri_date(cells[2]),
			"description": description,
			"party": mandiri_party(remarks),
			# the file has no reference column of its own
			"reference": "",
			"deposit": amount(cells[5]),
			"withdrawal": amount(cells[6]),
			"balance": amount(cells[7]),
		})
	if not out:
		frappe.throw(_("The Mandiri statement has no transactions."), title=_("Empty Statement"))

	# No totals are printed under a Mandiri export, so the balance it carries on every line stands in for them: each
	# must be the one before it plus the credit less the debit. A file cut short mid-way, or with a line changed,
	# breaks the chain at the first line that does not follow.
	for before, line in zip(out, out[1:]):
		expected = flt(before["balance"]) + flt(line["deposit"]) - flt(line["withdrawal"])
		if abs(expected - flt(line["balance"])) > 0.005:
			frappe.throw(
				_("Line of {0}: its balance is {1}, but the line before it ({2}) plus this line's movement makes {3}. The file is incomplete or was edited.").format(
					line["date"], fmt_money(line["balance"], currency="IDR"),
					fmt_money(before["balance"], currency="IDR"), fmt_money(expected, currency="IDR"),
				),
				title=_("Statement Does Not Add Up"),
			)

	days = [line["date"].replace("-", "/") for line in out]
	period = f"{days[0]} - {days[-1]}"
	debit = sum(line["withdrawal"] for line in out)
	credit = sum(line["deposit"] for line in out)
	opening = flt(out[0]["balance"]) - flt(out[0]["deposit"]) + flt(out[0]["withdrawal"])
	return frappe._dict(
		bank="Mandiri", account_no=account_no, name="", period=period, lines=out,
		info=[[key, value] for key, value in (("No. rekening", account_no), ("Periode", period)) if value],
		footer=[
			["Saldo Awal", opening, ""],
			["Mutasi Debet", debit, str(len([line for line in out if line["withdrawal"]]))],
			["Mutasi Kredit", credit, str(len([line for line in out if line["deposit"]]))],
			["Saldo Akhir", flt(out[-1]["balance"]), ""],
		],
	)


def bca_raw(content):
	"""A KlikBCA Bisnis export as the bank wrote it: its account details (above its table), its lines (Tanggal
	Transaksi, Keterangan, Cabang, Jumlah, Saldo) and its totals (under its table)."""
	info, lines, footer = [], [], []
	in_table = False
	for row in rows_of(content):
		cells = [cell.strip() for cell in row]
		first = cells[0]
		if cells[:5] == BCA_HEADER:
			in_table = True
			continue
		if in_table and re.match(r"^(\d{2}/\d{2}(/\d{4})?|PEND)$", first, re.I):
			lines.append((cells + [""] * 5)[:5])
			continue
		if ":" in first and first != BCA_TITLE:
			key, _sep, value = first.partition(":")
			entry = (key.strip(), value.strip(), cells[1] if len(cells) > 1 else "")
			(footer if in_table and lines else info).append(entry)
	return frappe._dict(info=info, lines=lines, footer=footer)


def read_bca(content):
	"""The statement of a KlikBCA Bisnis export: its account, period, lines and own totals, checked."""
	raw = bca_raw(content)
	info = {key.lower(): value for key, value, _count in raw.info}
	totals = {key.lower(): (value, count) for key, value, count in raw.footer}
	lines = raw.lines
	account_no = re.sub(r"\D", "", info.get("no. rekening", ""))
	period = info.get("periode", "")
	year = (re.findall(r"\d{4}", period) or [str(getdate().year)])[-1]
	if not lines:
		frappe.throw(_("The BCA statement has no transactions."), title=_("Empty Statement"))

	out, pending = [], []
	for cells in lines:
		date, description, _branch, amount, _balance = cells
		value, _space, side = amount.rpartition(" ")
		value = flt(value.replace(",", ""))
		if side.upper() not in ("CR", "DB"):
			frappe.throw(_("Line of {0}: amount {1} is neither CR nor DB.").format(date, frappe.bold(amount)), title=_("Unreadable Statement"))
		if date.upper() == "PEND":
			# BCA writes PEND for a transaction it has taken but not yet given a value date. There is no
			# day to post it against, so it waits for the export that follows its settlement. The totals
			# printed under the table do count it, which is what the check below has to allow for.
			pending.append({"deposit": value if side.upper() == "CR" else 0, "withdrawal": value if side.upper() == "DB" else 0})
			continue
		day, month, *rest = date.split("/")
		party, reference = party_and_reference(description)
		out.append({
			"date": f"{day}-{month}-{rest[0] if rest else year}",
			"description": " ".join(description.split()),
			"party": party,
			"reference": reference,
			"deposit": value if side.upper() == "CR" else 0,
			"withdrawal": value if side.upper() == "DB" else 0,
			"balance": flt(_balance.replace(",", "")),
		})

	# its lines against its own totals: a statement cut short or edited is not imported. The bank counts
	# its pending lines in those totals, so they come off first — without that, a statement holding a
	# single PEND line could never be imported at all, and the message would blame the file for it.
	for key, field, label in (("mutasi kredit", "deposit", _("credit")), ("mutasi debet", "withdrawal", _("debit"))):
		if key not in totals:
			continue
		total, count = totals[key]
		total = flt(total.replace(",", "")) - sum(line[field] for line in pending)
		got = [line[field] for line in out if line[field]]
		expected = int(count) - len([line for line in pending if line[field]]) if count.strip().isdigit() else None
		if abs(sum(got) - total) > 0.005 or (expected is not None and expected != len(got)):
			frappe.throw(
				_("The statement's {0} lines ({1} lines, {2}) do not add up to its own total ({3} lines, {4}): the file is incomplete or was edited.").format(
					label, len(got), fmt_money(sum(got), currency="IDR"), "?" if expected is None else expected, fmt_money(total, currency="IDR")
				),
				title=_("Statement Does Not Add Up"),
			)

	# the lines held back are money the bank has already moved, so the preview says which and for how
	# much (bank_file_preview) rather than let the imported total quietly disagree with the statement
	return frappe._dict(
		bank="BCA", account_no=account_no, name=info.get("nama", ""), period=period, lines=out, pending=pending,
		info=[[key, value] for key, value, _count in raw.info],
		# (its totals as numbers: the bank writes 33,841,604,430.00, read here, not by the browser's number format)
		footer=[[key, flt(value.replace(",", "")), count] for key, value, count in raw.footer],
	)


def is_permata(content):
	rows = rows_of(content)
	return bool(rows) and [cell.strip() for cell in rows[0]][:5] == PERMATA_HEADER


def read_permata(content, file_name=""):
	"""The statement of a PermataNet export: its lines (Transaction Date dd/mm/yy, Transaction Type D / C, Amount,
	Reference Number, Description), opening and closing balance and grand totals, checked; its account number the one
	its file's name starts with."""
	amount = lambda text: flt(str(text or "").replace(",", "").replace("+", ""))
	out, opening, closing, totals = [], None, None, None
	for row in rows_of(content):
		cells = [cell.strip() for cell in row] + [""] * 10
		first = cells[0]
		label = first.lower()
		if re.match(r"^\d{2}/\d{2}/\d{2,4}$", first):
			day, month, year = first.split("/")
			side = cells[3].upper()
			if side not in ("D", "C"):
				frappe.throw(_("Line of {0}: transaction type {1} is neither D nor C.").format(first, frappe.bold(cells[3])), title=_("Unreadable Statement"))
			value = amount(cells[4])
			description = " ".join(cells[8].split())
			out.append({
				"date": f"{day}-{month}-{'20' + year if len(year) == 2 else year}",
				"description": description,
				"party": permata_party(description),
				"reference": cells[7] if cells[7].strip("0") else "",
				"deposit": value if side == "C" else 0,
				"withdrawal": value if side == "D" else 0,
			})
		elif label.startswith("opening balance"):
			opening = amount(cells[5] or cells[4])
		elif label.startswith("closing balance"):
			closing = amount(cells[5] or cells[4])
		elif label.startswith("grand total"):
			totals = (amount(cells[4]), amount(cells[5]))
	if not out:
		frappe.throw(_("The Permata statement has no transactions."), title=_("Empty Statement"))

	debit = sum(line["withdrawal"] for line in out)
	credit = sum(line["deposit"] for line in out)
	# its lines against its own totals, and its balances against them: a statement cut short or edited is not imported
	if totals and (abs(debit - totals[0]) > 0.005 or abs(credit - totals[1]) > 0.005):
		frappe.throw(
			_("The statement's lines (debit {0}, credit {1}) do not add up to its own grand total (debit {2}, credit {3}): the file is incomplete or was edited.").format(
				fmt_money(debit, currency="IDR"), fmt_money(credit, currency="IDR"), fmt_money(totals[0], currency="IDR"), fmt_money(totals[1], currency="IDR")
			),
			title=_("Statement Does Not Add Up"),
		)
	if opening is not None and closing is not None and abs(opening - debit + credit - closing) > 0.005:
		frappe.throw(
			_("The statement's opening balance {0}, less its debits and plus its credits, is not its closing balance {1}: the file is incomplete or was edited.").format(
				fmt_money(opening, currency="IDR"), fmt_money(closing, currency="IDR")
			),
			title=_("Statement Does Not Add Up"),
		)
	# each line's running balance from the opening one (the file has none)
	balance = opening or 0
	for line in out:
		balance += line["deposit"] - line["withdrawal"]
		line["balance"] = balance if opening is not None else None

	days = [line["date"].replace("-", "/") for line in out]
	period = f"{days[0]} - {days[-1]}"
	match = re.match(r"\s*(\d{6,})", file_name or "")
	account_no = match.group(1) if match else ""
	debits, credits = [line for line in out if line["withdrawal"]], [line for line in out if line["deposit"]]
	return frappe._dict(
		bank="Permata", account_no=account_no, name="", period=period, lines=out,
		info=[[key, value] for key, value in (("No. rekening", account_no), ("Periode", period)) if value],
		footer=[
			*([["Saldo Awal", opening, ""]] if opening is not None else []),
			["Mutasi Debet", debit, str(len(debits))],
			["Mutasi Kredit", credit, str(len(credits))],
			*([["Saldo Akhir", closing, ""]] if closing is not None else []),
		],
	)


def permata_party(description):
	"""Who a Permata line is from / to: "PB KE PT ASTRA INOVASI OTOMOTIF 702442141 PeB ..." -> PT ASTRA INOVASI
	OTOMOTIF (the name before the account number, after KE / DARI); anything else: no one."""
	match = re.match(r"^(?:PB|TRF|TRANSFER|SKN|RTGS|BI-?FAST|OVERBOOKING)\s+(?:KE|DARI)\s+(.+?)\s+\d{5,}", description.strip(), re.I)
	return match.group(1).strip() if match else ""


def party_and_reference(description):
	"""Who a line is from / to, and its reference, out of BCA's description.

	TRSF E-BANKING CR 0907/FTSCY/WS95031 187000.00  RAIHAN FAREZI          -> RAIHAN FAREZI
	TRSF E-BANKING DB 1607/FTSCY/WS95051 511657.00  REIMBURSE ...  ROSMALA -> ROSMALA (its note before it; see bca_name)
	BYR VIA E-BANKING 15/07  95051 PENERIMAAN NEGARA  042229097712538     -> PENERIMAAN NEGARA, 042229097712538
	Anything else (fees, interest, cash): no one."""
	text = description.strip()
	match = re.match(r"^(?:TRSF E-BANKING|BI-FAST|SWITCHING) (?:CR|DB)\s+\S+\s+[\d.,]+\s+(.*)$", text)
	if match:
		parts = [part.strip() for part in re.split(r"\s{2,}", match.group(1)) if part.strip()]
		return (bca_name(parts[-1]) if parts else ""), ""
	if text.startswith("BYR VIA E-BANKING"):
		parts = [part.strip() for part in re.split(r"\s{2,}", text) if part.strip()][1:]
		name = next((re.sub(r"^\d+\s+", "", part) for part in parts if re.search(r"[A-Za-z]", part)), "")
		reference = next((part for part in reversed(parts) if part.isdigit()), "")
		return name, reference
	return "", ""


def bca_name(part):
	"""BCA's party name: at most 18 characters, in capitals, at the end of the line (after the transfer's note when
	only one space parts them: SETOR PLT GALAXY MUH. ALWI HASANUDI -> MUH. ALWI HASANUDI, uang makan sanggar
	KUSMAWATI BA -> KUSMAWATI BA)."""
	if len(part) <= 18:
		return part
	name = []
	for word in reversed(part.split()):
		if word != word.upper() or len(" ".join([word, *name])) > 18:
			break
		name.insert(0, word)
	return " ".join(name) or part


def set_summary(doc, statement):
	"""The import's period (as its file states it, else its lines' first and last day), lines, totals in and out, and the
	balances the bank itself printed -- the closing one is what the Bank Reconciliation Tool compares against, and it had
	no source until now: the tool's own field starts empty, so its "Difference" was the whole ERP balance."""
	days = re.findall(r"(\d{2})/(\d{2})/(\d{4})", statement.period or "")
	dates = [getdate(f"{y}-{m}-{d}") for d, m, y in days] or sorted(getdate("-".join(reversed(line["date"].split("-")))) for line in statement.lines)
	doc.statement_from = dates[0] if dates else None
	doc.statement_to = dates[-1] if dates else None
	doc.statement_lines = len(statement.lines)
	doc.statement_credit = sum(line["deposit"] for line in statement.lines)
	doc.statement_debit = sum(line["withdrawal"] for line in statement.lines)
	opening, closing = statement_balances(statement)
	doc.statement_opening = opening
	doc.statement_closing = closing


def statement_balances(statement):
	"""The balance the bank's statement starts and ends at (None, None: the file carries no running balance).

	Both come off the lines rather than off the file's own wording, because only BCA prints a closing balance and only
	Permata prints an opening one, while both number every line: the last line's balance is where the statement ends,
	and the first line's balance before its own movement is where it began. Lines the bank has not yet valued (BCA's
	PEND) are not in `lines` and so cannot move either figure -- correctly, as the bank's own balance excludes them."""
	lines = [line for line in statement.lines if line.get("balance") is not None]
	if not lines:
		return None, None
	first = lines[0]
	return flt(first["balance"]) - flt(first["deposit"]) + flt(first["withdrawal"]), flt(lines[-1]["balance"])


GENERIC_BANK_WORDS = {"BANK", "PT", "TBK", "PERSERO", "INDONESIA"}


def bank_words(text):
	"""The words that actually name a bank, the ones every bank shares dropped."""
	return {word for word in re.findall(r"[A-Za-z]+", (text or "").upper()) if word not in GENERIC_BANK_WORDS}


def same_bank(account_bank, statement_bank):
	"""Does the Bank Account's bank name the bank whose statement this is?

	Not an equality test. A Bank record may be named for the account it belongs to — rcm's are
	("BANK BCA - 0710236119") — and comparing that against the "BCA" a statement declares refuses
	the bank its own file. Matching on the naming words instead still tells BCA from MANDIRI, and
	an unnamed side is not evidence of a mismatch.
	"""
	wanted, have = bank_words(statement_bank), bank_words(account_bank)
	return not wanted or not have or bool(wanted & have)


def account_number_of(row):
	"""The account's number: its own field, else the digits its name carries.

	bank_account_no is empty on every Bank Account here, the number living in the name instead, and
	without this fallback the one check standing between a statement and the wrong ledger is simply
	switched off. Six digits or more, so a branch code or a year in a name is not mistaken for one.
	"""
	for value in (row.get("bank_account_no"), row.get("account_name"), row.get("bank")):
		runs = re.findall(r"\d{6,}", value or "")
		if runs:
			return max(runs, key=len)
	return ""


def check_account(doc, statement):
	"""The statement is of the import's own account (by its number): another account's is refused."""
	row = frappe.db.get_value(
		"Bank Account", doc.bank_account, ["bank", "bank_account_no", "account_name"], as_dict=True
	) or frappe._dict()
	bank = row.get("bank") or ""
	number = account_number_of(row)
	# (its bank first: a Permata file has no account number inside, only in its name)
	if bank and statement.bank and not same_bank(bank, statement.bank):
		frappe.throw(
			_("This file is a {0} statement, not one of {1} ({2}).").format(frappe.bold(statement.bank), frappe.bold(doc.bank_account), bank),
			title=_("Another Bank's Statement"),
		)
	# A different account number is said, not refused. The number is not always kept on the Bank
	# Account, the one in a file does not always match the one the company files it under, and the
	# person importing has already chosen which account this belongs to. Naming whose statement it
	# is leaves that judgement with them; the bank above stays a refusal, since a Mandiri file in a
	# BCA ledger is a different kind of mistake and the bank is read reliably.
	if statement.account_no and number and statement.account_no != number:
		frappe.msgprint(
			_("This file is the statement of account {0} ({1}), while {2} is account {3}. Check it is the right bank account before importing.").format(
				frappe.bold(statement.account_no), statement.name or "-", frappe.bold(doc.bank_account), number
			),
			title=_("Another Account's Statement"),
			indicator="orange",
		)


def check_not_imported(doc, statement):
	"""A statement's lines already in the account's Bank Transactions (an export uploaded again, or days overlapping
	one imported before): refused, each named, so nothing is in the account twice."""
	found = []
	for line in statement.lines:
		filters = {
			"bank_account": doc.bank_account,
			"date": getdate(datetime.strptime(line["date"], "%d-%m-%Y")),
			"deposit": line["deposit"],
			"withdrawal": line["withdrawal"],
			"docstatus": ["<", 2],
		}
		if line["reference"]:
			filters["reference_number"] = line["reference"]
		else:
			filters["description"] = line["description"]
		name = frappe.db.get_value("Bank Transaction", filters, "name")
		if name and name not in found:
			found.append(name)
	if found:
		shown = ", ".join(frappe.bold(name) for name in found[:5]) + (_(" and {0} more").format(len(found) - 5) if len(found) > 5 else "")
		frappe.throw(
			_("{0} of this statement's {1} lines are already in {2}'s Bank Transactions ({3}): this statement, or part of it, was imported before. Upload a statement of days not imported yet.").format(
				len(found), len(statement.lines), frappe.bold(doc.bank_account), shown
			),
			title=_("Already Imported"),
		)


def write_table(doc, source, statement):
	"""The table the import reads, as a file of the import (the bank's own file kept attached)."""
	buffer = io.StringIO()
	writer = csv.writer(buffer)
	writer.writerow([label for label, _f in COLUMNS])
	for line in statement.lines:
		writer.writerow([
			line["date"],
			line["description"],
			line["party"],
			line["reference"],
			f"{line['deposit']:.2f}" if line["deposit"] else "",
			f"{line['withdrawal']:.2f}" if line["withdrawal"] else "",
			doc.bank_account,
		])
	base = (source.file_name or "statement").rsplit(".", 1)[0]
	# (one table per import: the upload saves the import twice, server and form, and a replaced file is read again)
	for old in frappe.get_all("File", {"attached_to_doctype": doc.doctype, "attached_to_name": doc.name, "file_name": f"{base}-read.csv"}, pluck="name"):
		frappe.delete_doc("File", old, ignore_permissions=True)
	table = frappe.get_doc({
		"doctype": "File",
		"file_name": f"{base}-read.csv",
		"is_private": 1,
		"content": buffer.getvalue().encode(),
		"attached_to_doctype": doc.doctype,
		"attached_to_name": doc.name,
		# (as Import File's own: else Frappe attaches it a second time, as the field's file, on save)
		"attached_to_field": "import_file",
	}).insert(ignore_permissions=True)
	return table.file_url



def original_of(doc):
	"""The bank's own file of an import read into a table ("<its name>-read.csv"): kept attached beside it."""
	if not doc.import_file or not doc.import_file.lower().endswith("-read.csv"):
		return None
	files = frappe.get_all("File", {"attached_to_doctype": doc.doctype, "attached_to_name": doc.name}, ["file_url", "file_name"])
	# (its table by its own record's name: a table the same as another import's shares that one's file, and its url)
	read_name = next(
		(file.file_name for file in files if file.file_url == doc.import_file and (file.file_name or "").lower().endswith("-read.csv")),
		doc.import_file.rsplit("/", 1)[-1],
	)
	base = read_name[: -len("-read.csv")]
	for file in files:
		if file.file_name and file.file_name != read_name and file.file_name.rsplit(".", 1)[0] == base:
			return file.file_url
	return None


@frappe.whitelist()
def bank_file_preview(name: str) -> dict | None:
	"""The import's bank file for its preview: its account details, its lines as they will be imported (the date, the
	description, the amount in or out, the account, the bank's running balance), its totals (None: not a bank's own
	file, ERPNext's own preview shown)."""
	doc = frappe.get_doc("Bank Statement Import", name)
	doc.check_permission("read")
	url = original_of(doc)
	if not url:
		return None
	file = frappe.get_doc("File", {"file_url": url})
	content = file.get_content()
	if isinstance(content, bytes):
		content = content.decode("utf-8-sig", errors="replace")
	statement = read_statement(content, file.file_name)
	if not statement:
		return None
	pending = statement.get("pending") or []
	return {
		"bank": statement.bank,
		"bank_account": doc.bank_account,
		"account_no": statement.get("account_no"),
		"holder": statement.get("name"),
		"period": statement.get("period"),
		"file_name": url.rsplit("/", 1)[-1],
		"info": statement.info,
		"rows": [
			{
				"date": "-".join(reversed(line["date"].split("-"))),
				"description": line["description"],
				# the name the reader picked out of the bank's wording: the headline of the row,
				# with the bank's own text kept under it so nothing is hidden behind a guess
				"party": line.get("party") or "",
				"reference": line.get("reference") or "",
				"deposit": line["deposit"],
				"withdrawal": line["withdrawal"],
				"balance": line.get("balance"),
			}
			for line in statement.lines
		],
		"totals": {
			"deposit": sum(line["deposit"] for line in statement.lines),
			"withdrawal": sum(line["withdrawal"] for line in statement.lines),
			"count": len(statement.lines),
			"closing": statement.lines[-1].get("balance") if statement.lines else None,
		},
		"pending": {
			"count": len(pending),
			"deposit": sum(line["deposit"] for line in pending),
			"withdrawal": sum(line["withdrawal"] for line in pending),
		},
		"footer": statement.footer,
	}
