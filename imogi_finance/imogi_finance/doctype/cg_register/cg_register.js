// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

// CG Register: money received from a sender not known yet. Its bank transaction chosen fills the rest and shows what may be the
// same money booked already (Possible Match), always in the same place.
const IMF_CG_EXISTING = "Existing Journal";
const IMF_CG_CASH = "Cash";
const IMF_CG_BANK = "Bank Transaction";
const IMF_CG_GIVEN = ["company", "bank_account", "bank_ledger", "cg_account", "currency", "transaction_date", "posting_date", "sender_name", "bank_reference", "bank_description"];

frappe.ui.form.on("CG Register", {
	setup(frm) {
		frm.set_query("bank_transaction", () => ({ query: "imogi_finance.customer_guarantee.transaction_query" }));
		frm.set_query("journal_entry", () => ({ query: "imogi_finance.cg_special.journal_query", filters: { company: frm.doc.company } }));
		frm.set_query("cash_account", () => ({ filters: { company: frm.doc.company, account_type: "Cash", is_group: 0, disabled: 0 } }));
		frm.set_query("bank_account", () => ({ filters: { company: frm.doc.company, is_company_account: 1 } }));
		frm.set_query("cost_center", () => ({ filters: { company: frm.doc.company, is_group: 0 } }));
		imf_whole_rupiah("CG Register");
	},
	onload(frm) {
		if (frm.is_new() && !frm.doc.company) frm.set_value("company", frappe.defaults.get_user_default("Company"));
		// an amendment starts over: not the cancelled one's journal, status and balance
		if (frm.is_new() && frm.doc.amended_from)
			Object.assign(frm.doc, { status: "Draft", ...(frm.doc.source === IMF_CG_EXISTING ? {} : { journal_entry: null }), active_key: null, outstanding_amount: frm.doc.original_amount, cleared_amount: 0, reserved_amount: 0, proceed_reason: null, reversal_journal: null, reversal_date: null, reversal_reason: null });
	},
	refresh(frm) {
		// (cancelled with it, not before it: Frappe's "cancel all linked documents")
		frm.ignore_doctypes_on_cancel_all = ["Journal Entry", "Bank Transaction", "CG Clearing"];
		// what the bank transaction gives and the journal are there from the start, empty (nothing appears after a choice)
		const given = [...IMF_CG_GIVEN, "journal_entry", "aging_days", "bank_status"];
		imogi_finance.keep_empty_fields(frm, given);
		for (const fieldname of given) frm.refresh_field(fieldname);
		const colour = { Open: "orange", "Partially Cleared": "yellow", Cleared: "green", Reversed: "gray", Cancelled: "red" };
		if (frm.doc.docstatus && frm.doc.status) frm.page.set_indicator(__(frm.doc.status), colour[frm.doc.status] || "gray");
		// (open longer than CG Settings allows)
		const late = frm.doc.__onload?.late;
		frm.fields_dict.aging_days.$wrapper.find(".control-value").css("color", late ? "var(--red-600)" : "").attr("title", late ? __("Lewat batas {0} hari", [late]) : "");
		if (frm.doc.docstatus && frm.doc.journal_entry) {
			frm.add_custom_button(__("General Ledger"), () =>
				frappe.set_route("query-report", "General Ledger", {
					company: frm.doc.company,
					voucher_no: frm.doc.journal_entry,
					from_date: frm.doc.posting_date,
					to_date: frm.doc.posting_date,
				})
			);
		}
		// its owner found: a clearing of it
		if (frm.doc.docstatus === 1 && flt(frm.doc.outstanding_amount) > flt(frm.doc.reserved_amount) && frappe.model.can_create("CG Clearing")) {
			frm.add_custom_button(__("CG Clearing"), () => frappe.new_doc("CG Clearing", { cg_register: frm.doc.name }), __("Create"));
			frm.page.set_inner_btn_group_as_primary(__("Create"));
		}
		if (frm.doc.__onload?.closed) imf_cg_reverse(frm);
		// (new from a Bank Transaction's button: chosen already, not filled yet)
		imf_cg_look(frm, frm.is_new() && (frm.doc.source === IMF_CG_CASH ? !frm.doc.transaction_date : frm.doc.source === IMF_CG_BANK && !frm.doc.bank_account));
	},
	source(frm) {
		if (frm.doc.docstatus) return;
		Object.assign(frm.doc, { bank_transaction: null, cash_account: null, evidence: null, journal_entry: null, journal_row: null });
		return imf_cg_look(frm, true);
	},
	original_amount(frm) {
		if (frm.doc.docstatus) return;
		frm.set_value("outstanding_amount", frm.doc.original_amount);
		if (frm.doc.source === IMF_CG_CASH) imf_cg_look(frm);
	},
	cash_account(frm) {
		if (frm.doc.docstatus || frm.doc.source !== IMF_CG_CASH) return;
		frm.set_value("bank_ledger", frm.doc.cash_account);
		imf_cg_look(frm);
	},
	transaction_date(frm) {
		if (frm.doc.docstatus || frm.doc.source === IMF_CG_BANK) return;
		frm.doc.aging_days = frm.doc.transaction_date ? Math.max(moment(frappe.datetime.get_today()).diff(frm.doc.transaction_date, "days"), 0) : 0;
		frm.refresh_field("aging_days");
		if (frm.doc.source === IMF_CG_CASH) imf_cg_look(frm);
	},
	// a journal posted before: its line on the CG account (asked when it has several), its date and what is left of it
	async journal_entry(frm) {
		if (frm.doc.docstatus || frm.doc.source !== IMF_CG_EXISTING) return;
		const journal = frm.doc.journal_entry;
		frm.doc.journal_row = null;
		imf_cg_take(frm, {});
		if (!journal) return;
		const lines = await frappe.xcall("imogi_finance.cg_special.journal_lines", { journal_entry: journal, company: frm.doc.company, register: frm.is_new() ? null : frm.doc.name });
		if (frm.doc.journal_entry !== journal) return;
		if (!lines.length) {
			frappe.show_alert({ message: __("{0} tidak punya sisa untuk didaftarkan.", [journal]), indicator: "orange" });
			return frm.set_value("journal_entry", null);
		}
		const take = (line) => {
			frm.doc.journal_row = line.row;
			imf_cg_take(frm, {
				bank_account: line.bank_account,
				bank_ledger: line.bank_ledger,
				posting_date: line.posting_date,
				transaction_date: line.cheque_date || line.posting_date,
				bank_reference: line.cheque_no,
				bank_description: line.user_remark,
				original_amount: line.available,
				outstanding_amount: line.available,
			});
			if (!frm.doc.cost_center && line.cost_center) frm.set_value("cost_center", line.cost_center);
			frm.dirty();
		};
		if (lines.length === 1) return take(lines[0]);
		const label = (line) => [`#${line.idx}`, format_currency(line.available, null, 0), line.user_remark].filter(Boolean).join(" · ");
		frappe.prompt(
			{ fieldname: "line", fieldtype: "Select", label: __("CG Line"), reqd: 1, options: lines.map(label) },
			({ line }) => take(lines.find((row) => label(row) === line)),
			__("Which line is this receipt?"),
			__("Choose")
		);
	},
	// (the bank transaction opened before is not shown as it was: read again)
	on_submit: (frm) => frappe.model.clear_doc("Bank Transaction", frm.doc.bank_transaction),
	after_cancel: (frm) => frappe.model.clear_doc("Bank Transaction", frm.doc.bank_transaction),
	bank_transaction(frm) {
		if (frm.doc.docstatus) return;
		return imf_cg_look(frm, true);
	},
	// a branch has a cost center of its own: either one gives the other
	branch: (frm) => imf_cg_counterpart(frm, "branch", "cost_center"),
	cost_center: (frm) => imf_cg_counterpart(frm, "cost_center", "branch"),
});

async function imf_cg_counterpart(frm, from, to) {
	if (!frm.doc[from] || frm._imf_filling || frm.doc.docstatus) return;
	const { [to]: found } = await frappe.xcall("imogi_finance.customer_guarantee.counterpart", { [from]: frm.doc[from] });
	if (found && found !== frm.doc[to]) {
		frm._imf_filling = true;
		await frm.set_value(to, found);
		frm._imf_filling = false;
	}
}

// the chosen transaction's values (when just chosen) and what may be the same money
async function imf_cg_look(frm, fill) {
	const $area = frm.fields_dict.similar_html.$wrapper;
	const say = (text, tone = "muted") => $area.html(`<p class="text-${tone}" style="margin: 0">${text}</p>`);
	if (frm.doc.docstatus === 1 && flt(frm.doc.outstanding_amount) > flt(frm.doc.reserved_amount)) return imf_cg_suggest(frm, $area, say);
	if (frm.doc.docstatus) return say(__("Waktu Submit ada voucher atau transfer dengan nilai yang sama. Alasan melanjutkannya di sebelah."));
	const chosen = frm.doc.bank_transaction;
	if (fill) imf_cg_take(frm, {});
	if (frm.doc.source === IMF_CG_EXISTING) return;
	const cash = frm.doc.source === IMF_CG_CASH;
	if (cash && fill) {
		Object.assign(frm.doc, { transaction_date: frappe.datetime.get_today(), aging_days: 0 });
		frm.refresh_fields();
	}
	if (!chosen && !cash) return say(__("Pilih Bank Transaction dulu. Kalau ada voucher atau transfer dengan nilai yang sama, munculnya di sini."));
	const asked = (frm._imf_cg_asked = (frm._imf_cg_asked || 0) + 1);
	const { company, cash_account, original_amount, transaction_date } = frm.doc;
	const found = cash
		? await frappe.xcall("imogi_finance.customer_guarantee.describe_cash", { company, cash_account, original_amount: original_amount || 0, transaction_date })
		: await frappe.xcall("imogi_finance.customer_guarantee.describe", { bank_transaction: chosen, register: frm.is_new() ? null : frm.doc.name });
	if (asked !== frm._imf_cg_asked || frm.doc.bank_transaction !== chosen || frm.doc.docstatus) return;
	if (found.problem) return say(found.problem, "danger");
	if (fill) {
		if (!cash) imf_cg_take(frm, found.values);
		// (what is chosen already stays)
		for (const [fieldname, value] of Object.entries(found.defaults)) if (value && !frm.doc[fieldname]) frm.doc[fieldname] = value;
		frm.refresh_fields();
	}
	if (cash && !(cash_account && flt(original_amount) > 0)) return say(__("Isi Cash Account dan nilainya dulu. Kalau ada voucher dengan nilai yang sama, munculnya di sini."));
	const esc = frappe.utils.escape_html;
	const link = (row) => `<a href="${frappe.utils.get_form_link(row.doctype, row.name)}">${esc(row.name)}</a>`;
	const known = found.known.length
		? `<p class="text-muted" style="margin: 8px 0 0">${__("Kemungkinan besar ini pembayaran {0} dari {1}. Kalau benar, cukup Payment Entry biasa, tidak perlu CG.", [link(found.known[0]), esc(found.known[0].what)])}</p>`
		: "";
	if (!found.similar.length) {
		say(__("Tidak ada voucher atau transfer dengan nilai yang sama. Aman dilanjutkan."));
		return $area.append(known);
	}
	// (two lines each, so why it may be the same is read without scrolling sideways)
	const rows = found.similar.map(
		(row) => `<li style="padding: 6px 0; border-bottom: 1px solid var(--border-color)">
			<div style="white-space: nowrap; overflow: hidden; text-overflow: ellipsis" title="${esc(row.what)}">${[link(row), frappe.datetime.str_to_user(row.date), esc(row.what)].filter(Boolean).join(" · ")}</div>
			<div class="text-muted">${esc(row.why)}</div></li>`
	);
	$area.html(`<ul style="list-style: none; margin: 0; padding: 0; max-height: 260px; overflow-y: auto">${rows.join("")}</ul>${known}`);
}

// at once, not field by field: nothing blinks, and a choice made right after is not emptied too
function imf_cg_take(frm, values) {
	for (const fieldname of IMF_CG_GIVEN) if (fieldname !== "company" || values.company) frm.doc[fieldname] = values[fieldname] ?? null;
	frm.doc.original_amount = flt(values.original_amount);
	frm.doc.outstanding_amount = flt(values.outstanding_amount);
	frm.doc.aging_days = values.transaction_date ? Math.max(moment(frappe.datetime.get_today()).diff(values.transaction_date, "days"), 0) : 0;
	frm.doc.bank_status = values.bank_account && frm.doc.source === IMF_CG_BANK ? "Unreconciled" : null;
	frm.refresh_fields();
}

// a submitted register: the invoices its money may pay or the transfer it may be, the strongest first; a click starts that clearing
function imf_cg_suggest(frm, $area, say) {
	const found = frm.doc.__onload?.suggestions || [];
	if (!found.length) return say(__("Belum ada invoice atau transfer yang cocok. Kalau pengirimnya sudah ketahuan, pakai Create > CG Clearing."));
	const esc = frappe.utils.escape_html;
	const can = frappe.model.can_create("CG Clearing");
	const rows = found.map(
		(row, i) => `<li style="display: flex; align-items: center; gap: 12px; padding: 6px 0; border-bottom: 1px solid var(--border-color)">
			<div style="flex: 1; min-width: 0">
				<div style="white-space: nowrap; overflow: hidden; text-overflow: ellipsis" title="${esc(row.what)}"><a href="${frappe.utils.get_form_link(row.doctype, row.name)}">${esc(row.name)}</a> · ${esc(row.what)}</div>
				<div class="text-muted">${format_currency(row.amount, frm.doc.currency, 0)} · ${esc(row.why)}</div>
			</div>
			<span class="indicator-pill ${row.strong ? "green" : "gray"}" style="flex: none">${row.strong ? __("Kuat") : __("Mungkin")}</span>
			${can ? `<button type="button" class="btn btn-default btn-xs" style="flex: none" data-row="${i}">${__("Clearing")}</button>` : ""}
		</li>`
	);
	$area.html(`<ul style="list-style: none; margin: 0; padding: 0; max-height: 300px; overflow-y: auto">${rows.join("")}</ul>`);
	$area.find("[data-row]").on("click", ({ currentTarget }) => {
		const row = found[currentTarget.dataset.row];
		frappe.imf_cg_clicked = { cg_register: frm.doc.name, clearing_type: row.clearing_type, customer: row.customer, name: row.name };
		frappe.new_doc("CG Clearing", { cg_register: frm.doc.name, clearing_type: row.clearing_type, ...(row.customer ? { customer: row.customer } : {}) });
	});
}
