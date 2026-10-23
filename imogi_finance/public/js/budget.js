// ERPNext's Budget as Budget Control shows it (loaded by doctype_js; the fields it replaces are hidden by
// setup.set_budget_ui):
// - its revision said in the headline (the budget it revises and the request that did it:
//   budget_control.get_budget_info);
// - its control actions as one table (control_matrix: budget_control_matrix.js, as a Budget Plan's);
// - an even distribution as one line right of its Distribute Equally check (its table as it is);
// - one label column for the form (auto_trust).
(() => {
	if (frappe._imf_budget_form) return;
	frappe._imf_budget_form = true;

	frappe.ui.form.on("Budget", {
		refresh(frm) {
			add_styles();
			window.auto_trust?.align_label_column?.(frm);
			imf_control_matrix(frm);
			render_distribution(frm);
			show_revision(frm);
			// made by a Budget Plan, changed by Additional Budget / Budget Reclass Requests (approved): not revised
			// by hand (budget_control.guard_new_budget)
			if (frm.doc.budget_against === "Cost Center") frm.remove_custom_button(__("Revise Budget"), __("Actions"));
		},
		distribute_equally: (frm) => render_distribution(frm),
		budget_amount: (frm) => render_distribution(frm),
		distribution_frequency: (frm) => render_distribution(frm),
	});

	const money = (value) => format_currency(value || 0, frappe.boot.sysdefaults.currency, 0);
	const link = (doctype, name) =>
		`<a href="/desk/${frappe.router.slug(doctype)}/${encodeURIComponent(name)}">${frappe.utils.escape_html(name)}</a>`;

	// an even distribution: one line right of its check (beside its editable box and its read-only one,
	// whichever shows); its table always shown under it
	function render_distribution(frm) {
		const control = frm.fields_dict.distribute_equally;
		if (!control) return;
		control.$wrapper.find(".imf-bd").remove();
		const rows = frm.doc.budget_distribution || [];
		if (!(frm.doc.distribute_equally && rows.length)) return;
		$(`<span class="imf-bd">${__("{0} periods ({1}) × {2} = {3}", [
			rows.length,
			__(frm.doc.distribution_frequency || "Monthly"),
			`<b>${money(flt(rows[0].amount))}</b>`,
			`<b>${money(frm.doc.budget_amount)}</b>`,
		])}</span>`)
			.appendTo(control.$wrapper.find(".input-area, .disp-area"))
			// inside the check's label: a click on the line does not tick the box
			.on("click", (e) => {
				e.preventDefault();
				e.stopPropagation();
			});
	}

	// its revision (the headline): the budget it revises and the request that did it, or the one revising it
	async function show_revision(frm) {
		if (frm.is_new() || !(frm.doc.revision_of || frm.doc.docstatus === 2 || frm.doc.budget_plan)) return;
		const info = await frappe.xcall("imogi_finance.budget_control.get_budget_info", { name: frm.doc.name });
		if (!info) return;
		const parts = [];
		if (frm.doc.budget_plan) parts.push(__("From {0}", [link("Budget Plan", frm.doc.budget_plan)]));
		if (info.revision_of) parts.push(__("Revision of {0}", [link("Budget", info.revision_of)]));
		if (info.revised_by) parts.push(__("by {0}", [link(info.revised_by.doctype, info.revised_by.name)]));
		if (info.revised_into) parts.push(__("Revised into {0}", [link("Budget", info.revised_into)]));
		if (parts.length) frm.dashboard.set_headline(parts.join(" "), "blue");
	}

	function add_styles() {
		if (document.getElementById("imf-budget-styles")) return;
		$(`<style id="imf-budget-styles">
			/* the header's two columns 64 / 36: the account's name whole on one line (the left), the dates and
			   amount short (the right) */
			@media (min-width: 768px) {
				[data-page-route="Budget"] .form-section:has([data-fieldname="account"]) > .section-body > .form-column:first-child { flex: 0 0 64%; max-width: 64%; }
				[data-page-route="Budget"] .form-section:has([data-fieldname="account"]) > .section-body > .form-column:last-child { flex: 0 0 36%; max-width: 36%; }
			}
			[data-page-route="Budget"] .frappe-control:is([data-fieldname="account"], [data-fieldname="budget_amount"]) :is(.control-value, .like-disabled-input, input) { white-space: nowrap; }
			/* the distribution's line right of its check */
			[data-page-route="Budget"] .frappe-control[data-fieldname="distribute_equally"] :is(.input-area, .disp-area) .imf-bd { margin-left: 16px; vertical-align: middle; }
			.imf-bd { display: inline; white-space: nowrap; font-weight: 400; cursor: default; }
		</style>`).appendTo(document.head);
	}
})();
