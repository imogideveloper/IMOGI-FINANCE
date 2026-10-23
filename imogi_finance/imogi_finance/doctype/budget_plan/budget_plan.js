// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

// Budget Plan: a cost center's budget for a year in one form (its accounts and annual amounts, one monthly
// pattern, its actions); on submit one ERPNext Budget per account (budget_plan.py). Here: the account and cost
// center pickers, its months filled when Custom is chosen, its accounts from the budgets there are (Get
// Existing Budgets), the total, and an account × month table of what each month gets.
frappe.ui.form.on("Budget Plan", {
	setup(frm) {
		frm.set_query("cost_center", () => ({ filters: { company: frm.doc.company } }));
		frm.set_query("account", "accounts", () => ({ filters: { company: frm.doc.company, is_group: 0, root_type: "Expense" } }));
	},
	async onload(frm) {
		if (!frm.is_new()) return;
		// its control actions as Budget Control Settings has them by default
		const settings = await frappe.db.get_doc("Budget Control Settings");
		const controls = Object.keys(settings).filter((field) => /^(applicable_on|action_if)_/.test(field));
		await frm.set_value(Object.fromEntries(controls.map((field) => [field, settings[field] ?? ""])));
		imf_control_matrix(frm);
		if (!frm.doc.company) frm.set_value("company", frappe.defaults.get_user_default("Company"));
		if (!frm.doc.fiscal_year) {
			const year = await erpnext.utils.get_fiscal_year(frappe.datetime.get_today());
			if (year) frm.set_value("fiscal_year", year);
		}
	},
	refresh(frm) {
		imf_plan_styles();
		window.auto_trust?.align_label_column?.(frm);
		if (frm.doc.docstatus === 0) {
			frm.add_custom_button(__("Get Existing Budgets"), () => imf_plan_existing(frm));
		}
		imf_plan_matrix(frm);
		imf_control_matrix(frm);
	},
	fiscal_year: (frm) => imf_plan_months(frm, true),
	distribution: (frm) => imf_plan_months(frm, false),
	accounts_remove: (frm) => imf_plan_total(frm),
	periods_remove: (frm) => imf_plan_matrix(frm),
});

frappe.ui.form.on("Budget Plan Account", {
	account: (frm) => imf_plan_matrix(frm),
	amount: (frm) => imf_plan_total(frm),
});

frappe.ui.form.on("Budget Plan Period", {
	percent: (frm) => imf_plan_matrix(frm),
});

function imf_plan_total(frm) {
	frm.set_value("total_amount", (frm.doc.accounts || []).reduce((sum, row) => sum + flt(row.amount), 0));
	imf_plan_matrix(frm);
}

// Custom: the year's months, evenly (the user then sets each); Equal: none
async function imf_plan_months(frm, year_changed) {
	if (frm.doc.distribution !== "Custom" || !frm.doc.fiscal_year) {
		if (frm.doc.distribution !== "Custom") frm.clear_table("periods");
		frm.refresh_field("periods");
		return imf_plan_matrix(frm);
	}
	if ((frm.doc.periods || []).length && !year_changed) return imf_plan_matrix(frm);
	const months = await frappe.xcall("imogi_finance.imogi_finance.doctype.budget_plan.budget_plan.get_months", {
		fiscal_year: frm.doc.fiscal_year,
	});
	frm.clear_table("periods");
	const share = flt(100 / months.length, 3);
	months.forEach((month) => frm.add_child("periods", { ...month, percent: share }));
	frm.refresh_field("periods");
	imf_plan_matrix(frm);
}

async function imf_plan_existing(frm) {
	if (!(frm.doc.company && frm.doc.cost_center && frm.doc.fiscal_year)) {
		frappe.msgprint(__("Choose the Company, Cost Center and Fiscal Year first."));
		return;
	}
	const { message: rows } = await frm.call("get_existing_budgets");
	if (!rows?.length) {
		frappe.msgprint(__("{0} has no budget for {1} yet.", [frm.doc.cost_center, frm.doc.fiscal_year]));
		return;
	}
	frm.clear_table("accounts");
	// each control field as most of them have it (the plan's); an account's other annual action kept on its line
	const most = (field) => {
		const counts = {};
		rows.forEach((row) => (counts[row[field] ?? ""] = (counts[row[field] ?? ""] || 0) + 1));
		return Object.keys(counts).sort((a, b) => counts[b] - counts[a])[0];
	};
	const fields = Object.keys(rows[0]).filter((field) => /^(applicable_on|action_if)_/.test(field));
	await frm.set_value(Object.fromEntries(fields.map((field) => [field, field.startsWith("applicable_on") ? cint(most(field)) : most(field) || ""])));
	const annual = most("action_if_annual_budget_exceeded");
	rows.forEach((row) =>
		frm.add_child("accounts", {
			account: row.account,
			amount: row.amount,
			annual_action: row.action_if_annual_budget_exceeded !== annual ? row.action_if_annual_budget_exceeded : "",
		})
	);
	imf_control_matrix(frm);
	frm.refresh_field("accounts");
	imf_plan_total(frm);
	frappe.show_alert({ message: __("{0} budgets taken: on submit they are revised to the plan.", [rows.length]), indicator: "blue" });
}

// account × month: what each month gets (in millions, one decimal: twelve months fit a laptop), each account's
// year and the totals
function imf_plan_matrix(frm) {
	const field = frm.fields_dict.matrix_html;
	if (!field) return;
	const accounts = (frm.doc.accounts || []).filter((row) => row.account && flt(row.amount));
	if (!accounts.length) {
		field.$wrapper.html(`<div class="imf-pm-empty">${__("Add accounts and their annual amounts to see each month.")}</div>`);
		return;
	}
	const months =
		frm.doc.distribution === "Custom" && (frm.doc.periods || []).length
			? frm.doc.periods.map((row) => ({ label: (row.period || "").split(" ")[0], percent: flt(row.percent) }))
			: moment.monthsShort().map((label) => ({ label, percent: 100 / 12 }));
	const millions = (value) => format_number(value / 1e6, null, 1);
	const short = (name) => frappe.utils.escape_html((name || "").replace(/ - [^-]+$/, "").replace(/^[\d.]+ - /, ""));
	const totals = months.map(() => 0);
	const body = accounts
		.map((row) => {
			const cells = months.map((month, i) => {
				const value = (flt(row.amount) * month.percent) / 100;
				totals[i] += value;
				return `<td>${millions(value)}</td>`;
			});
			return `<tr><th title="${frappe.utils.escape_html(row.account)}">${short(row.account)}</th>${cells.join("")}<td class="imf-pm-year">${millions(row.amount)}</td></tr>`;
		})
		.join("");
	const percent_total = months.reduce((sum, month) => sum + month.percent, 0);
	field.$wrapper.html(`
		<div class="imf-pm">
			<table>
				<thead><tr><th>${__("Account")}</th>${months.map((month) => `<td>${month.label}</td>`).join("")}<td class="imf-pm-year">${__("Year")}</td></tr></thead>
				<tbody>${body}</tbody>
				<tfoot><tr><th>${__("Total")}</th>${totals.map((value) => `<td>${millions(value)}</td>`).join("")}<td class="imf-pm-year">${millions(
					frm.doc.total_amount || accounts.reduce((sum, row) => sum + flt(row.amount), 0)
				)}</td></tr></tfoot>
			</table>
			<div class="imf-pm-note">${__("In millions of {0}.", [frappe.boot.sysdefaults.currency])} ${
				Math.abs(percent_total - 100) > 0.1 ? `<span class="text-danger">${__("The months add up to {0}%, not 100%.", [format_number(percent_total, null, 2)])}</span>` : ""
			}</div>
		</div>`);
}

function imf_plan_styles() {
	if (document.getElementById("imf-plan-styles")) return;
	$(`<style id="imf-plan-styles">
		.imf-pm table { width: 100%; border-collapse: collapse; font-size: var(--text-sm); font-variant-numeric: tabular-nums; }
		.imf-pm :is(th, td) { padding: 6px 5px; border-bottom: 1px solid var(--border-color); white-space: nowrap; }
		.imf-pm td { text-align: right; }
		.imf-pm th { text-align: left; font-weight: 500; color: var(--text-color); }
		.imf-pm thead :is(th, td) { background: var(--at-sidebar-active-bg, var(--subtle-fg)); color: var(--text-muted); font-weight: 500; }
		.imf-pm tfoot :is(th, td) { font-weight: 600; color: var(--heading-color); border-bottom: none; }
		.imf-pm .imf-pm-year { font-weight: 600; padding-left: 12px; }
		.imf-pm tbody tr:hover :is(th, td) { background: var(--bg-blue); }
		.imf-pm-note { color: var(--text-muted); font-size: var(--text-xs); margin-top: 6px; }
		.imf-pm-empty { color: var(--text-muted); padding: 6px 0; }
	</style>`).appendTo(document.head);
}
