// The Control Action table of a budget (the Account Budget, ERPNext's Budget) and of a Budget Plan, the same
// fields on both: a row per document kind (its check, its annual and monthly action), editable as its fields are
// (on a submitted Account Budget its actions, allowed on submit; on a submitted plan nothing). Drawn into the
// form's control_matrix field (loaded by doctype_js before each form's own script).
window.imf_control_matrix = (() => {
	// (where it applies, its check, its annual and monthly action fields)
	const CONTROLS = [
		["Actual Expenses", "applicable_on_booking_actual_expenses", "action_if_annual_budget_exceeded", "action_if_accumulated_monthly_budget_exceeded"],
		["Purchase Order", "applicable_on_purchase_order", "action_if_annual_budget_exceeded_on_po", "action_if_accumulated_monthly_budget_exceeded_on_po"],
		["Material Request", "applicable_on_material_request", "action_if_annual_budget_exceeded_on_mr", "action_if_accumulated_monthly_budget_exceeded_on_mr"],
		["Cumulative Expense", "applicable_on_cumulative_expense", "action_if_annual_exceeded_on_cumulative_expense", "action_if_accumulated_monthly_exceeded_on_cumulative_expense"],
	];
	const ACTIONS = ["", "Stop", "Warn", "Ignore"];

	function render(frm) {
		const field = frm.fields_dict.control_matrix;
		if (!field) return;
		add_styles();
		const editable = (fieldname) => {
			const df = frappe.meta.get_docfield(frm.doctype, fieldname, frm.doc.name);
			return frm.doc.docstatus === 0 || (frm.doc.docstatus === 1 && df?.allow_on_submit);
		};
		const rows = CONTROLS.filter(([, check]) => !(check === "applicable_on_cumulative_expense" && frm._imf_legacy_budget)).map(
			([label, check, annual, monthly]) => {
				const on = !!frm.doc[check];
				const select = (fieldname) =>
					`<select class="form-control imf-bm-select" data-field="${fieldname}" ${on && editable(fieldname) ? "" : "disabled"}>${ACTIONS.map(
						(action) => `<option value="${action}" ${frm.doc[fieldname] === action ? "selected" : ""}>${action ? __(action) : "—"}</option>`
					).join("")}</select>`;
				return `<tr class="${on ? "" : "imf-bm-off"}">
					<td><label class="imf-bm-check"><input type="checkbox" data-field="${check}" ${on ? "checked" : ""} ${editable(check) ? "" : "disabled"}>
						<span>${__(label)}</span></label></td>
					<td>${select(annual)}</td>
					<td>${select(monthly)}</td>
				</tr>`;
			}
		);
		field.$wrapper.html(`
			<table class="imf-bm">
				<thead><tr><th>${__("Applies to")}</th><th>${__("Annual Action")}</th><th>${__("Monthly Action")}</th></tr></thead>
				<tbody>${rows.join("")}</tbody>
			</table>
			<div class="imf-bm-note">${__("Stop: refused · Warn: told · Ignore: not checked")}</div>
			<div class="imf-bm-note imf-bm-note-2">${__("Monthly: the budget up to that month · Expense Requests and Payment Vouchers follow Actual Expenses")}</div>`);
		field.$wrapper.find("[data-field]").on("change", async (e) => {
			const fieldname = e.currentTarget.dataset.field;
			await frm.set_value(fieldname, e.currentTarget.type === "checkbox" ? (e.currentTarget.checked ? 1 : 0) : e.currentTarget.value);
			render(frm);
		});
		// the old controller has no cumulative check: its row left out
		if (frm._imf_legacy_budget === undefined) {
			frappe.db.get_single_value("Accounts Settings", "use_legacy_budget_controller").then((value) => {
				frm._imf_legacy_budget = !!value;
				if (value) render(frm);
			});
		}
	}

	function add_styles() {
		if (document.getElementById("imf-bm-styles")) return;
		$(`<style id="imf-bm-styles">
			.imf-bm { width: 100%; max-width: 760px; border-collapse: collapse; font-size: var(--text-base); }
			.imf-bm th { color: var(--text-muted); font-weight: 500; font-size: var(--text-sm); text-align: left; padding: 6px 10px;
				border-bottom: 1px solid var(--border-color); white-space: nowrap; }
			.imf-bm td { padding: 6px 10px; border-bottom: 1px solid var(--border-color); white-space: nowrap; vertical-align: middle; }
			.imf-bm td:first-child { width: 40%; }
			.imf-bm-check { display: inline-flex; align-items: center; gap: 10px; margin: 0; font-weight: 500; cursor: pointer; }
			.imf-bm-check input { margin: 0; }
			.imf-bm-off .imf-bm-check span { color: var(--text-muted); }
			.imf-bm-select { height: 28px; width: 140px; padding: 2px 8px; }
			.imf-bm-note { color: var(--text-muted); font-size: var(--text-sm); margin-top: 8px; }
			.imf-bm-note-2 { margin-top: 2px; }
		</style>`).appendTo(document.head);
	}

	return render;
})();
