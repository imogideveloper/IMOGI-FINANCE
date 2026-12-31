// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

frappe.ui.form.on("Approval Setting", {
	refresh(frm) {
		// the summary the list shows, set on save: not on the form (the table says it)
		frm.toggle_display(["rules_summary", "approvers_summary"], false);
		// the branch is for the list's filter: the Scope says what the setting covers
		frm.toggle_display("cost_center_group", false);
		label_by_level(frm);
		render_coverage(frm);
	},
	// another level: its own kind of cost center (none for National: the company's)
	level(frm) {
		if (frm.doc.cost_center) frm.set_value("cost_center", null);
		label_by_level(frm);
	},
	setup(frm) {
		// the cost centers of the user's branch (all for a manager), one line each and nothing else in the list
		// (see cost_center_query); no company filter: the company is the cost center's
		frm.set_query("cost_center", () => ({
			query: "imogi_finance.imogi_finance.doctype.approval_setting.approval_setting.cost_center_query",
			filters: { level: frm.doc.level },
		}));
		frm.set_df_property("cost_center", "only_select", 1);
		// an Expense Request's rule: an expense account; a Payment Voucher's: any account it may pay to / from
		frm.set_query("expense_account", "approval_lines", (doc, cdt, cdn) => ({
			filters: {
				company: frm.doc.company,
				is_group: 0,
				...(locals[cdt][cdn].applies_to === "Payment Voucher" ? {} : { root_type: "Expense" }),
			},
		}));
		// the All Other Accounts line says so in its Expense Account cell (it has no account of its own)
		const account = frappe.meta.get_docfield("Approval Line", "expense_account");
		// (a purchase / budget line has none: every purchase / budget request)
		account.formatter = (value, df, options, doc) =>
			doc?.applies_to === "Purchase (RFQ/PO)"
				? `<span class="text-muted">${__("Every purchase")}</span>`
				: doc?.applies_to === "Budget"
				? `<span class="text-muted">${__("Every budget request")}</span>`
				: doc?.applies_to === "Transfer Application"
				? `<span class="text-muted">${__("Every transfer application")}</span>`
				: doc?.applies_to === "Accrual Release Request"
				? `<span class="text-muted">${__("Every accrual release")}</span>`
				: doc?.applies_to === "CG Clearing"
				? `<span class="text-muted">${__("Every CG clearing")}</span>`
				: doc?.all_accounts
				? `<span class="text-muted">${__("All other accounts")}</span>`
				: frappe.form.get_formatter("Link")(value, df, options, doc);
	},
});

frappe.ui.form.on("Approval Line", {
	// a line opened: a Maximum Amount of 0 (no upper limit) shown empty, its "No limit" placeholder then
	form_render(frm, cdt, cdn) {
		const form = frm.fields_dict.approval_lines.grid.grid_rows_by_docname[cdn]?.grid_form;
		for (const level of [1, 2, 3]) imf_no_limit(form?.fields_dict[`level_${level}_max_amount`]);
	},
	// a purchase / budget line: no account
	applies_to(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (["Purchase (RFQ/PO)", "Budget", "Transfer Application", "Accrual Release Request", "CG Clearing"].includes(row.applies_to)) frappe.model.set_value(cdt, cdn, { expense_account: null, all_accounts: 0 });
		frm.refresh_field("approval_lines");
	},
	all_accounts(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (row.all_accounts && row.expense_account) frappe.model.set_value(cdt, cdn, "expense_account", null);
		frm.refresh_field("approval_lines");
	},
});

// an amount whose 0 means "no limit": shown empty (its placeholder says it), 0 when left empty
function imf_no_limit(control) {
	if (!control || control._imf_no_limit) return;
	control._imf_no_limit = true;
	const format_for_input = control.format_for_input.bind(control);
	control.format_for_input = (value) => (flt(value) ? format_for_input(value) : "");
	control.refresh();
}

// Cost Centers Covered: each cost center under the setting and the setting its Expense Requests / purchases go
// by (the nearest up the tree with rules for them): this one, a nearer one of its own, or none
function render_coverage(frm) {
	const field = frm.fields_dict.coverage_html;
	if (!field || frm.is_new()) return;
	frappe
		.xcall("imogi_finance.imogi_finance.doctype.approval_setting.approval_setting.get_coverage", { name: frm.doc.name })
		.then((rows) => {
			const short = (name) => frappe.utils.escape_html((name || "").replace(/ - [^-]+$/, ""));
			const cell = (setting) =>
				setting === frm.doc.name
					? `<span class="imf-cov-this">${frappe.utils.icon("check", "sm")} ${__("This setting")}</span>`
					: setting
					? `<a href="/desk/approval-setting/${encodeURIComponent(setting)}" class="imf-cov-other">${short(setting)}</a>`
					: `<span class="imf-cov-none">${__("No approver")}</span>`;
			const count = (key) => rows.filter((row) => row[key] === frm.doc.name).length;
			field.$wrapper.html(`
				<div class="imf-cov">
					<div class="imf-cov-summary">${__("This setting approves the Expense Requests of {0}, the Payment Vouchers of {1}, the purchases of {2}, the budget requests of {3}, the transfer applications of {4}, the accrual releases of {5} and the CG clearings of {6} of the {7} cost centers under it; the others go by a nearer setting of their own.", [count("expense"), count("payment"), count("purchase"), count("budget"), count("transfer"), count("release"), count("cg"), rows.length])}</div>
					<table class="imf-cov-table">
						<thead><tr><th>${__("Cost Center")}</th><th>${__("Expense Request")}</th><th>${__("Payment Voucher")}</th><th>${__("Purchase (RFQ/PO)")}</th><th>${__("Budget")}</th><th>${__("Transfer")}</th><th>${__("Release")}</th><th>${__("CG")}</th></tr></thead>
						<tbody>${rows
							.map(
								(row, i) =>
									// a heading for each group (branch / head office), its cost centers under it
									(rows.length > 1 && row.group !== rows[i - 1]?.group
										? `<tr class="imf-cov-group"><td colspan="8">${short(row.group)}</td></tr>`
										: "") +
									`<tr><td class="${rows.length > 1 ? "imf-cov-name" : ""}">${short(row.cost_center)}</td><td>${cell(row.expense)}</td><td>${cell(row.payment)}</td><td>${cell(row.purchase)}</td><td>${cell(row.budget)}</td><td>${cell(row.transfer)}</td><td>${cell(row.release)}</td><td>${cell(row.cg)}</td></tr>`
							)
							.join("")}</tbody>
					</table>
				</div>`);
			add_coverage_styles();
		});
}

function add_coverage_styles() {
	if (document.getElementById("imf-cov-styles")) return;
	$(`<style id="imf-cov-styles">
		.imf-cov-summary { color: var(--text-muted); margin-bottom: 8px; }
		.imf-cov-table { width: 100%; border-collapse: collapse; font-size: var(--text-base); }
		.imf-cov-table th, .imf-cov-table td { padding: 6px 8px; white-space: nowrap; border-bottom: 1px solid var(--border-color); }
		.imf-cov-table th { color: var(--text-muted); font-weight: 500; font-size: var(--text-sm); }
		.imf-cov-this { color: var(--green-600); display: inline-flex; align-items: center; gap: 4px; }
		.imf-cov-this .icon { stroke: currentColor; }
		.imf-cov-none { color: var(--red-600); }
		.imf-cov-group td { font-weight: 600; color: var(--heading-color); background: var(--subtle-fg); padding-top: 8px; }
		.imf-cov-name { padding-left: 20px !important; }
	</style>`).appendTo(document.head);
}

// the cost center field as what the level picks: a Branch (a group) or a Cost Center
function label_by_level(frm) {
	frm.set_df_property("cost_center", "label", frm.doc.level === "Branch" ? __("Branch") : __("Cost Center"));
}
