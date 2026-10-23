// The Budget tab of the Expense Request and the Payment Voucher (loaded with each by doctype_js): each line's
// ERPNext Budget as the document stands on the screen (budget_control.get_status): the year's budget, actual,
// reserved (other documents), this document, available, and available to date (up to this month). Over a
// budget: said on the Details tab too. Checked again on submit (budget_control.check).
(() => {
	if (frappe._imf_budget_panel) return;
	frappe._imf_budget_panel = true;

	const LINE_FIELDS = {
		"Expense Request Item": ["expense_account", "cost_center", "amount", "discount_amount"],
		"Administrative Payment Voucher Item": ["account", "cost_center", "amount"],
	};

	for (const doctype of ["Expense Request", "Administrative Payment Voucher"]) {
		frappe.ui.form.on(doctype, {
			refresh: (frm) => schedule(frm, 0),
			request_date: (frm) => schedule(frm),
			posting_date: (frm) => schedule(frm),
			direction: (frm) => schedule(frm),
			company: (frm) => schedule(frm),
			items_remove: (frm) => schedule(frm),
		});
	}
	for (const [child, fields] of Object.entries(LINE_FIELDS)) {
		frappe.ui.form.on(child, Object.fromEntries(fields.map((field) => [field, (frm) => schedule(frm)])));
	}

	// while lines are typed: once they settle
	function schedule(frm, delay = 600) {
		clearTimeout(frm._imf_budget_timer);
		frm._imf_budget_timer = setTimeout(() => load(frm), delay);
	}

	async function load(frm) {
		const field = frm.fields_dict.budget_html;
		if (!field) return;
		add_styles();
		const doc = frm.doc;
		if (doc.doctype === "Administrative Payment Voucher" && doc.direction !== "Pay") {
			field.$wrapper.html(`<div class="imf-bud-empty">${__("Budget is checked for money paid out (Pay) only.")}</div>`);
			headline(frm, []);
			return;
		}
		let rows;
		try {
			rows = await frappe.xcall("imogi_finance.budget_control.get_status", { doc });
		} catch (e) {
			return;
		}
		if (frm.doc !== doc && frm.doc.name !== doc.name) return;
		render(frm, rows || []);
		headline(frm, rows || []);
	}

	const number = (value) => format_number(value || 0, null, 0);
	const short = (name) => frappe.utils.escape_html((name || "").replace(/ - [^-]+$/, ""));

	function render(frm, rows) {
		const $wrapper = frm.fields_dict.budget_html.$wrapper;
		if (!rows.length) {
			$wrapper.html(`<div class="imf-bud-empty">${__("Add lines (account, cost center, amount) to see their budget.")}</div>`);
			return;
		}
		const over = rows.filter((row) => row.budget && (row.over || row.over_to_date));
		const stop = over.some((row) => (row.over && row.annual_action === "Stop") || (row.over_to_date && row.monthly_action === "Stop"));
		const none = rows.every((row) => !row.budget);
		// (Company's Exception Budget Approver Role, the user's: a Stop warns only)
		const passed = rows.find((row) => row.exception_role)?.exception_role;
		const [label, color] = rows.some((row) => row.check_off)
			? [__("Budget not checked on submit (Budget Control Settings)"), "gray"]
			: none
			? [__("No budget set for these lines"), "gray"]
			: over.length
			? stop && passed
				? [__("Over budget: Stop passed by your role {0}, submit will warn", [__(passed)]), "orange"]
				: [stop ? __("Over budget: submit is refused") : __("Over budget: submit will warn"), stop ? "red" : "orange"]
			: [__("Within budget"), "green"];
		const accounts = [...new Set(rows.map((row) => row.account))];
		const body = accounts
			.map((account) => {
				const lines = rows.filter((row) => row.account === account);
				return (
					`<tr class="imf-bud-account"><td colspan="7">${frappe.utils.escape_html(account)}</td></tr>` +
					lines
						.map((row) => {
							const where = short(row.budget_cost_center || row.cost_center);
							const of = row.budget && row.budget_cost_center !== row.cost_center
								? `<span class="imf-bud-note" title="${__("The budget of the group above {0}", [short(row.cost_center)])}">(${short(row.cost_center)})</span>`
								: "";
							if (!row.budget) {
								return `<tr><td class="imf-bud-cc">${where}</td><td colspan="3" class="imf-bud-none">${__("No budget set")}</td><td class="imf-bud-num">${number(row.this)}</td><td colspan="2"></td></tr>`;
							}
							const cls = (value) => (value < 0 ? "imf-bud-num imf-bud-bad" : "imf-bud-num");
							return `<tr>
								<td class="imf-bud-cc">${where} ${of}</td>
								<td class="imf-bud-num">${number(row.budget_amount)}</td>
								<td class="imf-bud-num">${number(row.actual)}</td>
								<td class="imf-bud-num">${number(row.committed)}</td>
								<td class="imf-bud-num imf-bud-this">${number(row.this)}</td>
								<td class="${cls(row.remaining)}">${number(row.remaining)}</td>
								<td class="${cls(row.remaining_to_date)}">${number(row.remaining_to_date)}</td>
							</tr>`;
						})
						.join("")
				);
			})
			.join("");
		$wrapper.html(`
			<div class="imf-bud">
				<div class="imf-bud-head"><span class="indicator-pill ${color}">${label}</span></div>
				<table class="imf-bud-table">
					<thead><tr>
						<th>${__("Cost Center")}</th>
						<th class="imf-bud-num">${__("Budget")}</th>
						<th class="imf-bud-num">${__("Actual (GL)")}</th>
						<th class="imf-bud-num">${__("Reserved (Others)")}</th>
						<th class="imf-bud-num">${__("This Document")}</th>
						<th class="imf-bud-num">${__("Available")}</th>
						<th class="imf-bud-num">${__("To Date")}</th>
					</tr></thead>
					<tbody>${body}</tbody>
				</table>
				<div class="imf-bud-legend">
					<div>${__("In {0}, the year's budget. Reserved (Others): other requests / vouchers not invoiced or posted yet, and unbilled orders; this document is in This Document (the Budget Control Dashboard's Reserved counts it too).", [frappe.boot.sysdefaults.currency])}</div>
					<div>${__("Available = Budget − Actual − Reserved − This · To Date: with the budget up to this month.")}</div>
				</div>
			</div>`);
	}

	// over a budget: said on the Details tab too (the Budget tab has the figures)
	function headline(frm, rows) {
		const over = rows.filter((row) => row.budget && (row.over || row.over_to_date));
		if (frm._imf_budget_headline) frm.dashboard.clear_headline();
		frm._imf_budget_headline = false;
		if (!over.length || frm.doc.docstatus === 2) return;
		const names = [...new Set(over.map((row) => `${short(row.budget_cost_center)} · ${short(row.account)}`))];
		frm.dashboard.set_headline(__("Over budget: {0}. See the Budget tab.", [names.join(", ")]), "orange");
		frm._imf_budget_headline = true;
	}

	function add_styles() {
		if (document.getElementById("imf-bud-styles")) return;
		$(`<style id="imf-bud-styles">
			.imf-bud-head { margin-bottom: 10px; }
			.imf-bud-table { width: 100%; border-collapse: collapse; font-size: var(--text-base); }
			.imf-bud-table th, .imf-bud-table td { padding: 6px 10px; white-space: nowrap; border-bottom: 1px solid var(--border-color); }
			.imf-bud-table th { color: var(--text-muted); font-weight: 500; font-size: var(--text-sm); background: var(--at-sidebar-active-bg, var(--subtle-fg)); }
			.imf-bud-table tbody tr:not(.imf-bud-account):hover td { background: var(--bg-blue); }
			.imf-bud-num { text-align: right; font-variant-numeric: tabular-nums; }
			.imf-bud-account td { font-weight: 600; color: var(--heading-color); padding-top: 10px; }
			.imf-bud-cc { padding-left: 20px !important; }
			.imf-bud-note { color: var(--text-muted); font-size: var(--text-sm); }
			.imf-bud-this { font-weight: 600; }
			.imf-bud-bad { color: var(--red-600); font-weight: 600; }
			.imf-bud-none { color: var(--text-muted); }
			.imf-bud-empty { color: var(--text-muted); padding: 8px 0; }
			.imf-bud-legend { color: var(--text-muted); font-size: var(--text-sm); margin-top: 10px; line-height: 1.6; }
		</style>`).appendTo(document.head);
	}
})();
