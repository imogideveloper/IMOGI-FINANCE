// Approval Setting list: the cost center / branch (National for the company's), in the cost center tree's
// order; its level, its rules, the approvers of each level, Active / Inactive.
const imf_short = (name) => (name || "").replace(/ - [^-]+$/, "");
const approver = (value) => (value ? `<span>${frappe.utils.escape_html(value)}</span>` : `<span class="text-muted">—</span>`);

frappe.listview_settings["Approval Setting"] = {
	add_fields: ["is_active", "cost_center", "level", "tree_depth"],
	hide_name_filter: true,
	// the cost center (the ID too) first, once (auto_trust list_view_columns.js)
	subject_field: "cost_center",
	drop_columns: ["name"],
	get_indicator(doc) {
		return doc.is_active ? [__("Active"), "green", "is_active,=,1"] : [__("Inactive"), "gray", "is_active,=,0"];
	},
	formatters: {
		// "National" for the company's root, each branch / cost center indented under the one above it (plain
		// text: Frappe escapes the subject; non-breaking spaces)
		cost_center: (value, df, doc) =>
			"\u00a0".repeat(Math.max(cint(doc?.tree_depth) - 1, 0) * 4) +
			(doc?.level === "National" ? __("National") : imf_short(value)),
		cost_center_group: (value) =>
			value ? `<span title="${frappe.utils.escape_html(value)}">${frappe.utils.escape_html(imf_short(value))}</span>` : "",
		// the documents it has rules for, short (one line): their names, or initials where the list is narrow
		// (auto_trust CSS, at-as-list); the full summary (accounts) on hover
		rules_summary: (value) => {
			const text = value || "";
			const kinds = [
				[/account/, __("Expense"), "ER"],
				[/voucher/, __("Voucher"), "PV"],
				[/purchase/, __("Purchase"), "PO"],
				[/budget/, __("Budget"), __("Budget")],
				[/transfer/, __("Transfer"), "TA"],
				[/bank entr/, __("Bank Entry"), "BE"],
			].filter(([pattern]) => pattern.test(text));
			const join = (index) => frappe.utils.escape_html(kinds.map((kind) => kind[index]).join(" · "));
			return `<span title="${frappe.utils.escape_html(text)}"><span class="imf-rules-long">${join(1)}</span><span class="imf-rules-short">${join(2)}</span></span>`;
		},
		// a level without an approver: said so
		level_1_summary: (value) => approver(value),
		level_2_summary: (value) => approver(value),
		level_3_summary: (value) => approver(value),
	},
	onload(listview) {
		// the title field's filter (Frappe adds it): the Level / Branch filters say it, its label cut there
		listview.page.fields_dict.cost_center?.$wrapper.hide();
	},
	refresh(listview) {
		// a short label: "Add Approval Setting" leaves the breadcrumb no room on a laptop
		const $btn = listview.page.btn_primary;
		const label = __("Add Setting");
		if ($btn?.length && $btn.attr("data-label") !== label) {
			$btn.attr({ "data-label": label, title: __("Add Approval Setting") });
			$btn.find(".hidden-xs").html(`<span>${label}</span>`);
		}
	},
};
