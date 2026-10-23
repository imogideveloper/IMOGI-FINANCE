// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

// Tax Period Closing: last month by default; its PPN as a worksheet (Keluaran, Masukan, the Masukan carried
// from before, then Kurang Bayar or Lebih Bayar) and the month's invoices whose tax invoice is still to review
// (each to its invoice and tax invoice), recalculated on every save; the registers of the month a click away.
const IMF_TPC_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

frappe.ui.form.on("Tax Period Closing", {
	onload(frm) {
		if (!frm.is_new()) return;
		const last = moment().subtract(1, "month");
		if (!frm.doc.company) frm.set_value("company", frappe.defaults.get_user_default("Company"));
		// (the month's Select starts on January: set unless it came with the new document)
		if (!frappe.route_options?.month) frm.set_value("month", IMF_TPC_MONTHS[last.month()]);
		if (!frappe.route_options?.year) frm.set_value("year", last.year());
	},
	refresh(frm) {
		imf_tpc_styles();
		window.auto_trust?.align_label_column?.(frm);
		imf_tpc_summary(frm);
		imf_tpc_review(frm);
		if (!frm.is_new()) {
			const filters = { company: frm.doc.company, from_date: frm.doc.from_date, to_date: frm.doc.to_date };
			frm.add_custom_button(__("VAT Input Register"), () => frappe.set_route("query-report", "VAT Input Register", filters), __("View"));
			frm.add_custom_button(__("VAT Output Register"), () => frappe.set_route("query-report", "VAT Output Register", filters), __("View"));
		}
	},
});

const imf_tpc_money = (value) => format_currency(value || 0, frappe.boot.sysdefaults.currency, 0);

// the PPN worksheet: what is netted, line by line, to the result
function imf_tpc_summary(frm) {
	const field = frm.fields_dict.summary_html;
	if (!field) return;
	if (frm.is_new()) {
		field.$wrapper.html(`<div class="imf-tpc-empty">${__("Save to see the month's PPN.")}</div>`);
		return;
	}
	const d = frm.doc;
	const line = (label, value, cls = "", note = "") =>
		`<div class="imf-tpc-line ${cls}"><span>${label}${note ? ` <span class="imf-tpc-note">${note}</span>` : ""}</span><span>${value}</span></div>`;
	const lines = [line(__("PPN Keluaran this month"), imf_tpc_money(d.ppn_output))];
	if (flt(d.ppn_output_before)) {
		lines.push(line(__("PPN Keluaran from before"), imf_tpc_money(d.ppn_output_before), "imf-tpc-warn", __("an earlier month not netted")));
	}
	lines.push(line(__("PPN Masukan this month"), `− ${imf_tpc_money(d.ppn_input)}`));
	if (flt(d.ppn_input_before)) {
		lines.push(line(__("PPN Masukan carried forward"), `− ${imf_tpc_money(d.ppn_input_before)}`, "", __("kompensasi")));
	}
	const result = flt(d.ppn_carry_forward)
		? line(__("PPN Lebih Bayar"), imf_tpc_money(d.ppn_carry_forward), "imf-tpc-result imf-tpc-good", __("carried to next month"))
		: line(__("PPN Kurang Bayar"), imf_tpc_money(d.ppn_payable), "imf-tpc-result", __("to pay"));
	const pph = line(__("PPh withheld this month"), imf_tpc_money(d.pph_total), "imf-tpc-pph", __("paid as its own"));
	field.$wrapper.html(`<div class="imf-tpc-sheet">${lines.join("")}${result}${pph}</div>`);
}

// the invoices to review before the month can be closed
async function imf_tpc_review(frm) {
	const field = frm.fields_dict.review_html;
	if (!field) return;
	if (frm.is_new()) {
		field.$wrapper.html("");
		return;
	}
	const counts = `<div class="imf-tpc-counts">${__("{0} invoices · {1} verified", [frm.doc.invoices || 0, frm.doc.verified || 0])}${
		frm.doc.to_review ? ` · <span class="text-danger">${__("{0} to review", [frm.doc.to_review])}</span>` : ""
	}</div>`;
	if (!frm.doc.to_review) {
		field.$wrapper.html(`${counts}<div class="imf-tpc-ok">${frappe.utils.icon("circle-check", "sm")} ${__("Every tax invoice of the month is verified.")}</div>`);
		return;
	}
	const rows = await frappe.xcall("imogi_finance.imogi_finance.doctype.tax_period_closing.tax_period_closing.get_review", { name: frm.doc.name });
	const pill = { "Needs Review": "orange", Mismatch: "red", "No Tax Invoice": "red" };
	const link = (doctype, name, text) => `<a href="/desk/${frappe.router.slug(doctype)}/${encodeURIComponent(name)}">${frappe.utils.escape_html(text || name)}</a>`;
	const body = rows
		.map(
			(row) => `<tr>
				<td>${row.side === "Input" ? __("Masukan") : __("Keluaran")}</td>
				<td>${link(row.voucher_type, row.voucher_no)}</td>
				<td>${frappe.utils.escape_html(row.party_name || row.party || "")}</td>
				<td>${row.tax_invoice ? link("Tax Invoice OCR Upload", row.tax_invoice, row.tax_invoice_no) : "—"}</td>
				<td><span class="indicator-pill ${pill[row.status] || "gray"}">${__(row.status)}</span></td>
				<td class="imf-tpc-num">${format_number(row.ppn, null, 0)}</td>
			</tr>`
		)
		.join("");
	field.$wrapper.html(`${counts}
		<table class="imf-tpc-review">
			<thead><tr><th>${__("PPN")}</th><th>${__("Invoice")}</th><th>${__("Party")}</th><th>${__("Tax Invoice")}</th><th>${__("Status")}</th><th class="imf-tpc-num">${__("PPN")}</th></tr></thead>
			<tbody>${body}</tbody>
		</table>`);
}

function imf_tpc_styles() {
	if (document.getElementById("imf-tpc-styles")) return;
	$(`<style id="imf-tpc-styles">
		.imf-tpc-empty { color: var(--text-muted); }
		.imf-tpc-sheet { max-width: 560px; font-variant-numeric: tabular-nums; }
		.imf-tpc-line { display: flex; justify-content: space-between; gap: 24px; padding: 7px 0; border-bottom: 1px solid var(--border-color);
			white-space: nowrap; }
		.imf-tpc-note { color: var(--text-muted); font-size: var(--text-sm); margin-left: 6px; }
		.imf-tpc-warn > span:first-child { color: var(--orange-600, #c2410c); }
		.imf-tpc-result { border-bottom: 2px solid var(--heading-color); font-weight: 600; color: var(--heading-color); font-size: var(--text-lg); }
		.imf-tpc-good { color: var(--green-700, #15803d); }
		.imf-tpc-pph { border-bottom: none; color: var(--text-muted); margin-top: 6px; }
		.imf-tpc-counts { margin-bottom: 8px; color: var(--text-color); }
		.imf-tpc-ok { display: flex; align-items: center; gap: 6px; color: var(--green-700, #15803d); }
		.imf-tpc-ok .icon { margin: 0; }
		.imf-tpc-review { width: 100%; border-collapse: collapse; font-size: var(--text-base); }
		.imf-tpc-review :is(th, td) { padding: 7px 10px; border-bottom: 1px solid var(--border-color); white-space: nowrap; text-align: left; }
		.imf-tpc-review th { color: var(--text-muted); font-weight: 500; font-size: var(--text-sm); background: var(--at-sidebar-active-bg, var(--subtle-fg)); }
		.imf-tpc-review tbody tr:hover td { background: var(--bg-blue); }
		.imf-tpc-review .imf-tpc-num { text-align: right; font-variant-numeric: tabular-nums; }
	</style>`).appendTo(document.head);
}
