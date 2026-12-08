// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

// Tax Profile: each PPN account picked from the company's own (no groups, the right side of the balance sheet),
// a new one filled with the tax accounts the chart has; its PPh accounts as the Tax Withholding Categories have
// them (set there: a category opens on a click)
frappe.ui.form.on("Tax Profile", {
	setup(frm) {
		// account_type "Tax", not root_type - reported live: PPN Input filtered by
		// root_type "Asset" showed every generic asset account (Bank, A/R, ...) and
		// none of the actual PPN accounts, because this company's own chart keeps
		// PPN Masukan under Liability alongside PPN Keluaran (confirmed live: every
		// Tax-type account here, all 8 of them, is root_type Liability) rather than
		// splitting it out to the Asset side the way the field's own description
		// assumed. account_type is what the chart itself tags these accounts with,
		// regardless of which side of the balance sheet a company chooses to park
		// them on.
		const query = () => ({ filters: { company: frm.doc.company, is_group: 0, account_type: "Tax" } });
		frm.set_query("ppn_input_account", query);
		frm.set_query("ppn_output_account", query);
		frm.set_query("ppn_payable_account", query);
	},
	onload(frm) {
		if (frm.is_new() && !frm.doc.company) frm.set_value("company", frappe.defaults.get_user_default("Company"));
	},
	refresh(frm) {
		window.auto_trust?.align_label_column?.(frm);
		imf_tax_profile_pph(frm);
	},
	async company(frm) {
		imf_tax_profile_pph(frm);
		if (!frm.is_new() || !frm.doc.company) return;
		const suggested = await frappe.xcall("imogi_finance.imogi_finance.doctype.tax_profile.tax_profile.suggest_accounts", {
			company: frm.doc.company,
		});
		await frm.set_value(suggested);
	},
});

async function imf_tax_profile_pph(frm) {
	const field = frm.fields_dict.pph_html;
	if (!field) return;
	if (!frm.doc.company) {
		field.$wrapper.html("");
		return;
	}
	const rows = await frappe.xcall("imogi_finance.imogi_finance.doctype.tax_profile.tax_profile.get_pph_accounts", {
		company: frm.doc.company,
	});
	const link = (doctype, name) => `<a href="/desk/${frappe.router.slug(doctype)}/${encodeURIComponent(name)}">${frappe.utils.escape_html(name)}</a>`;
	const body = rows.length
		? rows
				.map(
					(row) => `<tr><td>${link("Tax Withholding Category", row.category)}</td><td>${
						row.account ? frappe.utils.escape_html(row.account) : `<span class="text-danger">${__("No account for this company")}</span>`
					}</td></tr>`
				)
				.join("")
		: `<tr><td colspan="2" class="text-muted">${__("No Tax Withholding Category yet.")}</td></tr>`;
	field.$wrapper.html(`
		<table class="imf-tp-pph">
			<thead><tr><th>${__("Tax Withholding Category")}</th><th>${__("Payable Account")}</th></tr></thead>
			<tbody>${body}</tbody>
		</table>
		<div class="imf-tp-note">${__("Set on each Tax Withholding Category (its Accounts table, per company): one place for the payable account.")}</div>`);
	if (!document.getElementById("imf-tp-styles")) {
		$(`<style id="imf-tp-styles">
			.imf-tp-pph { width: 100%; border-collapse: collapse; font-size: var(--text-base); }
			.imf-tp-pph :is(th, td) { padding: 7px 10px; border-bottom: 1px solid var(--border-color); white-space: nowrap; text-align: left; }
			.imf-tp-pph th { color: var(--text-muted); font-weight: 500; font-size: var(--text-sm); background: var(--at-sidebar-active-bg, var(--subtle-fg)); }
			.imf-tp-pph tbody tr:hover td { background: var(--bg-blue); }
			.imf-tp-note { color: var(--text-muted); font-size: var(--text-sm); margin-top: 8px; }
		</style>`).appendTo(document.head);
	}
}
