// The budget requests (Additional Budget Request, Budget Reclass Request), loaded with each by doctype_js:
// their reason (from the list for their kind), account and cost center pickers, a budget's position (budget_control.get_position) and the approver's
// Approve / Reject; the form's two columns 61 / 39, the left one holding the cost centers and expense accounts
// (their names whole).
window.imf_budget_queries = function (frm, pairs) {
	// its reason from the list for its kind (Budget Request Reason), the ones in use
	frm.set_query("budget_reason", () => ({ filters: { applies_to: frm.doctype, disabled: 0 } }));
	for (const [cost_center, account] of pairs) {
		frm.set_query(cost_center, () => ({ filters: { company: frm.doc.company } }));
		frm.set_query(account, () => ({ filters: { company: frm.doc.company, is_group: 0, root_type: "Expense" } }));
	}
}

window.imf_budget_position = async function (frm, cost_center, account) {
	if (!(frm.doc.company && cost_center && account)) return {};
	return (
		(await frappe.xcall("imogi_finance.budget_control.get_position", {
			company: frm.doc.company,
			cost_center,
			account,
			date: frm.doc.posting_date,
		})) || {}
	);
}

window.imf_budget_approval_buttons = function (frm) {
	if (frm.doc.docstatus !== 1 || frm.doc.status !== "Pending Approval") return;
	if (frm.doc[`level_${frm.doc.current_level}_user`] !== frappe.session.user) return;
	frm.page.set_primary_action(__("Approve"), () =>
		frappe.confirm(__("Approve {0}?", [frm.doc.name]), () => frm.call("approve").then(() => frm.reload_doc()))
	);
	frm.add_custom_button(__("Reject"), () =>
		frappe.prompt(
			{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 },
			({ reason }) => frm.call("reject", { reason }).then(() => frm.reload_doc()),
			__("Reject {0}", [frm.doc.name]),
			__("Reject")
		)
	);
}

window.imf_budget_request_styles = function () {
	if (document.getElementById("imf-budget-request-styles")) return;
	const forms = ':is([data-page-route="Additional Budget Request"], [data-page-route="Budget Reclass Request"])';
	$(`<style id="imf-budget-request-styles">
		@media (min-width: 768px) {
			${forms} .form-section > .section-body > .form-column:first-child:not(:last-child) { flex: 0 0 61%; max-width: 61%; }
			${forms} .form-section > .section-body > .form-column:last-child:not(:first-child) { flex: 0 0 39%; max-width: 39%; }
		}
	</style>`).appendTo(document.head);
};

// the approval times without Frappe's time zone note under them (as the Expense Request's)
window.imf_budget_request_times = function (frm) {
	for (const fieldname of ["level_1_approved_on", "level_2_approved_on", "level_3_approved_on", "rejected_on"]) {
		const df = frm.fields_dict[fieldname]?.df;
		if (df) Object.assign(df, { hide_timezone: 1, description: "" });
	}
};
