// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

frappe.ui.form.on("Expense Request", {
	setup(frm) {
		// a line's cost center: one of the company's, not a group (the request's approvers are found from the one
		// all its lines are under, set on save)
		frm.set_query("cost_center", "items", () => ({ filters: { company: frm.doc.company, is_group: 0 } }));
		// in the grid without the company's suffix ("Bandung Cibiru Marketing - AT" -> "Bandung Cibiru Marketing"):
		// the column stays narrow enough for the rest; the line's form shows it whole
		const cost_center = frappe.meta.get_docfield("Expense Request Item", "cost_center", frm.doc.name);
		if (cost_center)
			cost_center.formatter = (value) => (value ? frappe.utils.escape_html(String(value).replace(/ - [^-]+$/, "")) : "");
		// the expense account by its name in the grid ("5110.011 - Biaya Kebutuhan Penjualan - AT" -> "Biaya Kebutuhan
		// Penjualan"); its number and full name on the line's form
		const account = frappe.meta.get_docfield("Expense Request Item", "expense_account", frm.doc.name);
		if (account)
			account.formatter = (value) =>
				value
					? `<span title="${frappe.utils.escape_html(value)}">${frappe.utils.escape_html(String(value).replace(/ - [^-]+$/, "").replace(/^[\d.]+ - /, ""))}</span>`
					: "";
		// a deferred line's prepaid account by its name (its number and full name on hover)
		const prepaid = frappe.meta.get_docfield("Expense Request Item", "prepaid_account", frm.doc.name);
		if (prepaid)
			prepaid.formatter = (value) =>
				value
					? `<span title="${frappe.utils.escape_html(value)}">${frappe.utils.escape_html(String(value).replace(/ - [^-]+$/, "").replace(/^[\d.]+ - /, ""))}</span>`
					: "";
		// its description as text (not a link), whole on hover
		const description = frappe.meta.get_docfield("Expense Request Item", "description", frm.doc.name);
		if (description)
			description.formatter = (value) =>
				value ? `<span title="${frappe.utils.escape_html(value)}">${frappe.utils.escape_html(value)}</span>` : "";
		imf_whole_rupiah("Expense Request", "Expense Request Item");
		// Any account of the company, not only the Expense branch. A request pays for things that do not
		// land in a profit-and-loss account at all -- a deposit, an advance, equipment -- and narrowing the
		// picker to root_type Expense meant those had to be booked somewhere they did not belong.
		// The server has always been this permissive: validate_accounts checks the company and that the
		// account is not a group, nothing more. Only the picker was narrower than the rule it enforced.
		frm.set_query("expense_account", "items", () => ({
			filters: { company: frm.doc.company, is_group: 0 },
		}));
		frm.set_query("ppn_template", () => ({ filters: { company: frm.doc.company, disabled: 0 } }));
		frm.set_query("project", "items", () => ({ filters: { company: frm.doc.company } }));
		frm.set_query("description", "items", () => ({ filters: { disabled: 0, applies_to: "Expense Request" } }));
	},

	onload(frm) {
		if (frm.is_new() && !frm.doc.company) {
			frm.set_value("company", frappe.defaults.get_user_default("Company"));
		}
		keep_empty_details(frm);
		// the approval times without Frappe's time zone note under them
		for (const fieldname of ["level_1_approved_on", "level_2_approved_on", "level_3_approved_on", "rejected_on"]) {
			const df = frm.fields_dict[fieldname]?.df;
			if (df) Object.assign(df, { hide_timezone: 1, description: "" });
		}
	},

	refresh(frm) {
		frm.trigger("load_rates");
		label_taxes(frm);
		// its number as the breadcrumb's last item (Frappe shows its supplier there): the number is how a request is
		// spoken of ("approve ER 21"); after Frappe has drawn the breadcrumb
		imf_number_title(frm, frm.doc.supplier_name || frm.doc.supplier);
		imf_approval_steps(frm);
		if (frm.doc.docstatus !== 1) return;
		const approver = frm.doc[`level_${frm.doc.current_level}_user`];
		if (frm.doc.status === "Pending Approval" && approver === frappe.session.user) {
			frm.page.set_primary_action(__("Approve"), () =>
				frappe.confirm(__("Approve {0}?", [frm.doc.name]), () =>
					frm.call("approve").then(() => frm.reload_doc())
				)
			);
			frm.add_custom_button(__("Reject"), () => reject(frm));
		}
		if (frm.doc.status === "Approved" && !frm.doc.purchase_invoice) {
			frm.add_custom_button(
				__("Purchase Invoice"),
				() =>
					frappe
						.call("imogi_finance.imogi_finance.doctype.expense_request.expense_request.make_purchase_invoice", {
							source_name: frm.doc.name,
						})
						.then((r) => {
							const doc = frappe.model.sync(r.message)[0];
							frappe.set_route("Form", doc.doctype, doc.name);
						}),
				__("Create")
			);
		}
	},

	ppn_template: (frm) => frm.trigger("load_rates"),
	// the supplier's own PPh category (Supplier > Tax Withholding Category), when none is chosen
	async supplier(frm) {
		if (!frm.doc.supplier || frm.doc.tax_withholding_category) return;
		const { message } = await frappe.db.get_value("Supplier", frm.doc.supplier, "tax_withholding_category");
		if (message?.tax_withholding_category) frm.set_value("tax_withholding_category", message.tax_withholding_category);
	},
	// the tax invoice's PPN: the rounding against the rate's
	fp_ppn: calculate,
	tax_invoice: calculate,
	// a PPh chosen: every line withheld, its Apply PPh ticked (a line it does not apply to is unticked in the
	// line's form); none: no line
	tax_withholding_category(frm) {
		const apply = frm.doc.tax_withholding_category ? 1 : 0;
		for (const row of frm.doc.items || []) {
			row.apply_pph = apply;
			row.pph_base = apply ? flt(row.net_amount) : 0;
		}
		frm.refresh_field("items");
		frm.trigger("load_rates");
	},
	request_date: (frm) => frm.trigger("load_rates"),

	load_rates(frm) {
		if (frm.doc.docstatus !== 0) return;
		frappe
			.call("imogi_finance.imogi_finance.doctype.expense_request.expense_request.get_tax_rates", {
				ppn_template: frm.doc.ppn_template,
				tax_withholding_category: frm.doc.tax_withholding_category,
				date: frm.doc.request_date,
			})
			.then((r) => {
				frm._rates = r.message;
				calculate(frm);
				label_taxes(frm);
			});
	},
});

frappe.ui.form.on("Expense Request Item", {
	amount: set_net_amount,
	discount_amount: set_net_amount,
	apply_pph(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		frappe.model.set_value(cdt, cdn, "pph_base", row.apply_pph ? row.net_amount : 0).then(() => calculate(frm));
	},
	pph_base: calculate,
	items_remove: calculate,
	items_add(frm, cdt, cdn) {
		// the cost center of the line above, else the user's default (frm._default_cost_center, e.g. their branch's)
		const rows = frm.doc.items || [];
		const above = rows.length > 1 ? rows[rows.length - 2].cost_center : null;
		const cost_center = above || frm._default_cost_center;
		if (cost_center) frappe.model.set_value(cdt, cdn, "cost_center", cost_center);
		// a new line takes the request's PPh
		if (frm.doc.tax_withholding_category) frappe.model.set_value(cdt, cdn, "apply_pph", 1);
	},
});

// net amount = amount - discount; the PPh base follows it (it can be changed after)
function set_net_amount(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	const net = flt(flt(row.amount) - flt(row.discount_amount), precision("net_amount", row));
	frappe.model.set_value(cdt, cdn, { net_amount: net, pph_base: row.apply_pph ? net : 0 }).then(() => calculate(frm));
}

// totals as the server sets them (ExpenseRequest.set_totals), shown while editing
function calculate(frm) {
	if (frm.doc.docstatus !== 0 || !frm._rates) return;
	const { ppn_rate, pph_rate } = frm._rates;
	const round = (v) => flt(v, precision("total", frm.doc));
	const items = frm.doc.items || [];
	const total = round(items.reduce((sum, row) => sum + flt(row.net_amount), 0));
	const pph_base = round(items.filter((row) => row.apply_pph).reduce((sum, row) => sum + flt(row.pph_base), 0));
	const total_ppn = round((total * ppn_rate) / 100);
	// the tax invoice's PPN less the rate's, within Max PPN Rounding: its rounding (as the server's ppn_rounding)
	const difference = frm.doc.ppn_template && frm.doc.tax_invoice && flt(frm.doc.fp_ppn) ? round(flt(frm.doc.fp_ppn) - total_ppn) : 0;
	const cap = flt(frm._rates.max_ppn_rounding);
	const ppn_rounding = difference && (!cap || Math.abs(difference) <= cap) ? difference : 0;
	const total_pph = frm.doc.tax_withholding_category ? round((pph_base * pph_rate) / 100) : 0;
	frm.set_value({
		ppn_rate,
		pph_rate,
		total,
		pph_base,
		total_ppn,
		ppn_rounding,
		total_pph,
		grand_total: round(total + total_ppn + ppn_rounding - total_pph),
	});
}

function reject(frm) {
	frappe.prompt(
		{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 },
		({ reason }) => frm.call("reject", { reason }).then(() => frm.reload_doc()),
		__("Reject {0}", [frm.doc.name]),
		__("Reject")
	);
}

// the totals labelled with their rates: "PPN 11%", "PPh 23 2%" (the category's name before " - ")
function label_taxes(frm) {
	const ppn_rate = frm._rates?.ppn_rate ?? frm.doc.ppn_rate;
	const pph_rate = frm._rates?.pph_rate ?? frm.doc.pph_rate;
	const rate = (value) => `${format_number(value, null, value % 1 ? 2 : 0)}%`;
	const pph_name = (frm.doc.tax_withholding_category || "").split(" - ")[0] || __("PPh");
	frm.set_df_property("total_ppn", "label", frm.doc.ppn_template && ppn_rate ? `${__("PPN")} ${rate(ppn_rate)}` : __("PPN"));
	// the template said with its rate ("Purchase Tax" alone does not say what it charges)
	frm.set_df_property("ppn_template", "description", frm.doc.ppn_template && ppn_rate ? __("PPN {0} of the DPP", [rate(ppn_rate)]) : "");
	frm.set_df_property("total_pph", "label", frm.doc.tax_withholding_category && pph_rate ? `${pph_name} ${rate(pph_rate)}` : __("PPh"));
}

// The Details tab the same once submitted: its fields shown also empty (Frappe hides an empty read-only field,
// so a request without PPh or supplier invoice number would lose those rows); hidden ones and those whose
// depends_on is false stay hidden
function keep_empty_details(frm) {
	if (frm._imf_keep_empty) return;
	frm._imf_keep_empty = true;
	let on_details = true;
	for (const df of frm.meta.fields) {
		if (df.fieldtype === "Tab Break") {
			on_details = df.fieldname === "details_tab";
			continue;
		}
		const control = frm.fields_dict[df.fieldname];
		if (!on_details || !control?.get_status || frappe.model.no_value_type.includes(df.fieldtype)) continue;
		const get_status = control.get_status.bind(control);
		control.get_status = (explain) => {
			const status = get_status(explain);
			const hidden = control.df.hidden || control.df.hidden_due_to_dependency;
			return status === "None" && !hidden && frm.doc.docstatus > 0 ? "Read" : status;
		};
	}
}
