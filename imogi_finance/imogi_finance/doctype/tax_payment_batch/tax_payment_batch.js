// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

// Tax Payment Batch: last month by default; the PPh account from the company's (its Tax Withholding
// Categories'), paid from a bank or cash account; what the month owes, what was paid before, this payment and
// its due date (overdue / paid late in red), recalculated on save (the amount again when the tax, month or account changes).
const IMF_TXP_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

frappe.ui.form.on("Tax Payment Batch", {
	setup(frm) {
		frm.set_query("payment_account", () => ({
			filters: { company: frm.doc.company, is_group: 0, account_type: ["in", ["Bank", "Cash"]] },
		}));
		frm.set_query("pph_account", () => ({ filters: { name: ["in", frm._imf_pph_accounts || [""]] } }));
	},
	onload(frm) {
		if (!frm.is_new()) return;
		const last = moment().subtract(1, "month");
		if (!frm.doc.company) frm.set_value("company", frappe.defaults.get_user_default("Company"));
		if (!frappe.route_options?.month) frm.set_value("month", IMF_TXP_MONTHS[last.month()]);
		if (!frappe.route_options?.year) frm.set_value("year", last.year());
	},
	async refresh(frm) {
		imf_whole_rupiah("Tax Payment Batch");
		imf_txp_hints(frm);
		window.auto_trust?.align_label_column?.(frm);
		imf_txp_summary(frm);
		if (frm.doc.company) {
			frm._imf_pph_accounts = await frappe.xcall(
				"imogi_finance.imogi_finance.doctype.tax_payment_batch.tax_payment_batch.get_pph_accounts",
				{ company: frm.doc.company }
			);
		}
	},
	// (the amount owed again for another tax, month or account)
	tax_type: (frm) => frm.set_value("amount", 0),
	month: (frm) => frm.set_value("amount", 0),
	year: (frm) => frm.set_value("amount", 0),
	pph_account: (frm) => frm.set_value("amount", 0),
	payment_date: (frm) => imf_txp_summary(frm),
});

// the fields' hints (what to fill in) on a draft only: once submitted, nothing is filled in any more
function imf_txp_hints(frm) {
	for (const df of frm.meta.fields) {
		const control = frm.fields_dict[df.fieldname];
		if (!control || !df.description) continue;
		control._imf_hint ??= df.description;
		const hint = frm.doc.docstatus === 0 ? control._imf_hint : "";
		if (control.df.description !== hint) {
			control.df.description = hint;
			control.refresh();
		}
	}
}

function imf_txp_summary(frm) {
	const field = frm.fields_dict.summary_html;
	if (!field) return;
	if (frm.is_new()) {
		field.$wrapper.html(`<div class="text-muted">${__("Save to see what the month owes.")}</div>`);
		return;
	}
	const d = frm.doc;
	const money = (value) => format_currency(value || 0, frappe.boot.sysdefaults.currency, 0);
	// paid (on time or late), or a draft: overdue (past its due date), else due in some days
	const today = frappe.datetime.get_today();
	const days = (from, to) => Math.abs(frappe.datetime.get_diff(to, from));
	const late = d.docstatus === 1 ? d.payment_date > d.due_date : d.docstatus === 0 && d.due_date < today;
	const due_note =
		d.docstatus === 1
			? late
				? __("paid late")
				: __("paid on time")
			: d.docstatus === 0
			? late
				? days(d.due_date, today) === 1
					? __("overdue 1 day")
					: __("overdue {0} days", [days(d.due_date, today)])
				: d.due_date === today
				? __("due today")
				: __("in {0} days", [days(today, d.due_date)])
			: "";
	const source =
		d.tax_type === "PPN"
			? d.tax_period_closing
				? __("PPN Kurang Bayar of {0}", [`<a href="/desk/tax-period-closing/${encodeURIComponent(d.tax_period_closing)}">${d.tax_period_closing}</a>`])
				: `<span class="text-danger">${__("{0} {1} is not closed yet (Tax Period Closing)", [__(d.month), d.year])}</span>`
			: __("PPh withheld to {0} in {1} {2}", [frappe.utils.escape_html(d.payable_account || ""), __(d.month), d.year]);
	const left = flt(d.owed) - flt(d.paid_before) - (d.docstatus === 2 ? 0 : flt(d.amount));
	field.$wrapper.html(`
		<div class="imf-txp">
			<div class="imf-txp-source">${source}</div>
			<div class="imf-txp-line"><span>${__("Owed")}</span><span>${money(d.owed)}</span></div>
			${flt(d.paid_before) ? `<div class="imf-txp-line"><span>${__("Paid before")}</span><span>− ${money(d.paid_before)}</span></div>` : ""}
			<div class="imf-txp-line imf-txp-this"><span>${__("This payment")}</span><span>− ${money(d.amount)}</span></div>
			<div class="imf-txp-line imf-txp-left"><span>${__("Left to pay")}</span><span>${money(Math.max(left, 0))}</span></div>
			<div class="imf-txp-due ${late ? "imf-txp-late" : ""}">${frappe.utils.icon("calendar", "sm")} ${__("Due {0}", [
				frappe.datetime.str_to_user(d.due_date),
			])}${due_note ? ` · ${due_note}` : ""}</div>
		</div>`);
	if (!document.getElementById("imf-txp-styles")) {
		$(`<style id="imf-txp-styles">
			.imf-txp { max-width: 520px; font-variant-numeric: tabular-nums; }
			.imf-txp-source { color: var(--text-muted); margin-bottom: 6px; }
			.imf-txp-line { display: flex; justify-content: space-between; gap: 24px; padding: 7px 0; border-bottom: 1px solid var(--border-color); white-space: nowrap; }
			.imf-txp-this { color: var(--heading-color); font-weight: 500; }
			.imf-txp-left { font-weight: 600; color: var(--heading-color); border-bottom: 2px solid var(--heading-color); }
			.imf-txp-due { display: inline-flex; align-items: center; gap: 6px; margin-top: 10px; padding: 2px 10px; border-radius: 999px;
				background: var(--subtle-fg); color: var(--text-color); font-size: var(--text-sm); }
			.imf-txp-due .icon { margin: 0; }
			.imf-txp-late { background: var(--bg-red, #fee2e2); color: var(--red-700, #b91c1c); }
		</style>`).appendTo(document.head);
	}
}
