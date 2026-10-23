// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

// Internal Charge: a cost one cost center paid charged to the ones that bear it. Its lines (the cost centers
// charged) by amount or by percentage of the Amount to Charge, each line's account the charge's by default; the
// grid's accounts and cost centers by their name (whole on hover), amounts whole. Once submitted, an approver of
// one of its lines (the cost center it charges) approves / rejects their lines; finance posts it when its journal
// could not be posted on its last approval.
const IMF_ICH_POSTING_ROLES = ["Accounts Manager", "Accounts User", "System Manager"];
const IMF_ICH_SOURCES = ["Purchase Invoice", "Journal Entry", "Administrative Payment Voucher", "Expense Request"];

frappe.ui.form.on("Internal Charge", {
	setup(frm) {
		const company = () => frm.doc.company;
		frm.set_query("source_cost_center", () => ({ filters: { company: company(), is_group: 0 } }));
		frm.set_query("target_cost_center", "lines", () => ({
			filters: { company: company(), is_group: 0, name: ["!=", frm.doc.source_cost_center || ""] },
		}));
		frm.set_query("expense_account", () => ({ filters: { company: company(), is_group: 0, root_type: "Expense" } }));
		frm.set_query("expense_account", "lines", () => ({ filters: { company: company(), is_group: 0, root_type: "Expense" } }));
		frm.set_query("reference_doctype", () => ({ filters: { name: ["in", IMF_ICH_SOURCES] } }));
		frm.set_query("reference_name", () => ({ filters: { company: company(), docstatus: 1 } }));
		const short = (value, number) => {
			const text = String(value).replace(/ - [^-]+$/, "");
			return `<span title="${frappe.utils.escape_html(value)}">${frappe.utils.escape_html(number ? text.replace(/^[\d.]+ - /, "") : text)}</span>`;
		};
		const df = (fieldname) => frappe.meta.get_docfield("Internal Charge Line", fieldname, frm.doc.name);
		if (df("target_cost_center")) df("target_cost_center").formatter = (value) => (value ? short(value) : "");
		if (df("expense_account")) df("expense_account").formatter = (value) => (value ? short(value, true) : "");
		// (a percentage only when split by percentage)
		if (df("percentage"))
			df("percentage").formatter = (value) => (frm.doc.allocation_basis === "Percentage" && value != null ? `${flt(value, 2)}%` : "");
		imf_whole_rupiah("Internal Charge", "Internal Charge Line");
	},
	onload(frm) {
		if (frm.is_new() && !frm.doc.company) frm.set_value("company", frappe.defaults.get_user_default("Company"));
		for (const fieldname of ["rejected_on", "posted_on"]) {
			const df = frm.fields_dict[fieldname]?.df;
			if (df) Object.assign(df, { hide_timezone: 1, description: "" });
		}
	},
	refresh(frm) {
		imf_number_title(frm, frm.doc.reason);
		imf_approval_steps(frm);
		if (frm.doc.docstatus !== 1) return;
		const mine = (frm.doc.lines || []).filter((row) => row.line_status === "Pending" && row.approver === frappe.session.user);
		if (frm.doc.status === "Pending Approval" && mine.length) {
			const places = mine.map((row) => row.target_cost_center.replace(/ - [^-]+$/, "")).join(", ");
			frm.page.set_primary_action(__("Approve"), () =>
				frappe.confirm(__("Agree to charge {0}?", [`<b>${frappe.utils.escape_html(places)}</b>`]), () =>
					frm.call("approve").then(() => frm.reload_doc())
				)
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
		// approved, its journal not posted (a locked month): finance posts it
		if (frm.doc.status === "Approved" && !frm.doc.journal_entry && frappe.user.has_role(IMF_ICH_POSTING_ROLES)) {
			frm.page.set_primary_action(__("Post"), () =>
				frm.call("post").then((r) => {
					frappe.show_alert({ message: __("Posted: {0}", [r.message]), indicator: "green" });
					frm.reload_doc();
				})
			);
		}
	},
	allocation_basis(frm) {
		imf_ich_shares(frm);
		frm.refresh_field("lines");
	},
	total_to_charge: imf_ich_shares,
	// the charge's account: on the lines without one
	expense_account(frm) {
		for (const row of frm.doc.lines || []) {
			if (!row.expense_account && frm.doc.expense_account) frappe.model.set_value(row.doctype, row.name, "expense_account", frm.doc.expense_account);
		}
	},
});

frappe.ui.form.on("Internal Charge Line", {
	lines_add(frm, cdt, cdn) {
		if (frm.doc.expense_account) frappe.model.set_value(cdt, cdn, "expense_account", frm.doc.expense_account);
	},
	percentage: imf_ich_shares,
	amount: imf_ich_total,
	lines_remove: imf_ich_shares,
});

// by percentage: each line's amount its share of the Amount to Charge (the last the rest), as the server sets it
function imf_ich_shares(frm) {
	if (frm.doc.docstatus !== 0) return;
	if (frm.doc.allocation_basis === "Percentage") {
		const rows = frm.doc.lines || [];
		let left = flt(frm.doc.total_to_charge);
		rows.forEach((row, index) => {
			const amount = index === rows.length - 1 ? left : flt((flt(frm.doc.total_to_charge) * flt(row.percentage)) / 100, 2);
			left = flt(left - amount, 2);
			row.amount = amount;
		});
		frm.refresh_field("lines");
	}
	imf_ich_total(frm);
}

function imf_ich_total(frm) {
	if (frm.doc.docstatus !== 0) return;
	frm.set_value("total", (frm.doc.lines || []).reduce((sum, row) => sum + flt(row.amount), 0));
}
