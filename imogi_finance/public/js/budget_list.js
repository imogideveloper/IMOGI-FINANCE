// ERPNext's Budget list as Budget Control shows it (loaded by doctype_list_js; its columns by setup.set_budget_ui):
// the submitted ones by default (a revised budget is cancelled, its revision submitted), the cost center and
// account by their names (the full ones on hover), the amount in whole rupiah: one line each
frappe.listview_settings["Budget"] = {
	...(frappe.listview_settings["Budget"] || {}),
	filters: [["docstatus", "=", "1"]],
	// Frappe keeps the last filters a user had (and skips the default above): the submitted ones once per session
	onload(listview) {
		if (frappe._imf_budget_filtered) return;
		frappe._imf_budget_filtered = true;
		if (!listview.filter_area.get().some((filter) => filter[1] === "docstatus")) listview.filter_area.add([["Budget", "docstatus", "=", 1]]);
	},
	// shown as Account Budget (budget_names.js); a cost center's budget is made by a Budget Plan
	// (budget_control.guard_new_budget): its button opens one
	primary_action: () => frappe.new_doc("Budget Plan"),
	refresh(listview) {
		listview.page.set_title(__("Account Budget"));
		listview.page.btn_primary.find(".hidden-xs").html(`<span>${__("Add Budget Plan")}</span>`);
	},
	formatters: {
		cost_center: (value) =>
			`<span title="${frappe.utils.escape_html(value || "")}">${frappe.utils.escape_html((value || "").replace(/ - [^-]+$/, ""))}</span>`,
		// by its name (the number and full name on hover): one line on a laptop
		account: (value) =>
			`<span title="${frappe.utils.escape_html(value || "")}">${frappe.utils.escape_html((value || "").replace(/ - [^-]+$/, "").replace(/^[\d.]+ - /, ""))}</span>`,
		budget_amount: (value) => format_currency(value, frappe.boot.sysdefaults.currency, 0),
	},
};
