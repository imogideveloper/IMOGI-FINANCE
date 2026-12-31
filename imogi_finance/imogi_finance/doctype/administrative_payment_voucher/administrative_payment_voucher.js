// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

// Administrative Payment Voucher: money paid / received without an invoice, its lines each with their cost
// center (as an Expense Request's); approved (Pay) by the Approval Setting's Payment Voucher rules, then posted
// by finance (a Journal Entry).
const IMF_POSTING_ROLES = ["Accounts Manager", "Accounts User", "System Manager"];

frappe.ui.form.on("Administrative Payment Voucher", {
	setup(frm) {
		const company = () => frm.doc.company;
		frm.set_query("bank_account", () => ({
			filters: { company: company(), is_group: 0, account_type: ["in", ["Bank", "Cash"]] },
		}));
		frm.set_query("account", "items", () => ({ filters: { company: company(), is_group: 0 } }));
		frm.set_query("cost_center", "items", () => ({ filters: { company: company(), is_group: 0 } }));
		// the reasons of its direction (and those for either)
		frm.set_query("reason", () => ({
			filters: { disabled: 0, direction: ["in", [frm.doc.direction, ""]] },
		}));
		frm.set_query("party_type", () => ({ filters: { name: ["in", ["Supplier", "Customer", "Employee"]] } }));
		// its lines' description from the list for vouchers (Expense Description)
		frm.set_query("description", "items", () => ({ filters: { disabled: 0, applies_to: "Payment Voucher" } }));
		// the grid as the Expense Request's: the account by its name, the cost center without the company's
		// suffix (each whole on hover), the description as text
		const item = (fieldname) => frappe.meta.get_docfield("Administrative Payment Voucher Item", fieldname, frm.doc.name);
		const hover = (value, text) => `<span title="${frappe.utils.escape_html(value)}">${frappe.utils.escape_html(text)}</span>`;
		const formatters = {
			account: (value) => hover(value, String(value).replace(/ - [^-]+$/, "").replace(/^[\d.]+ - /, "")),
			cost_center: (value) => hover(value, String(value).replace(/ - [^-]+$/, "")),
			description: (value) => hover(value, value),
		};
		for (const [fieldname, format] of Object.entries(formatters)) {
			const df = item(fieldname);
			if (df) df.formatter = (value) => (value ? format(value) : "");
		}
		imf_whole_rupiah("Administrative Payment Voucher", "Administrative Payment Voucher Item");
	},

	onload(frm) {
		if (frm.is_new() && !frm.doc.company) frm.set_value("company", frappe.defaults.get_user_default("Company"));
		// the approval / posting times without Frappe's time zone note under them
		for (const fieldname of ["level_1_approved_on", "level_2_approved_on", "level_3_approved_on", "rejected_on", "posted_on"]) {
			const df = frm.fields_dict[fieldname]?.df;
			if (df) Object.assign(df, { hide_timezone: 1, description: "" });
		}
	},

	refresh(frm) {
		// (a refund of a Customer Guarantee: its clearing follows this one, not shown as it was)
		if (frm.doc.cg_clearing) frappe.model.clear_doc("CG Clearing", frm.doc.cg_clearing);
		imf_number_title(frm, frm.doc.reason);
		imf_party_name(frm);
		imf_approval_steps(frm);
		if (frm.doc.docstatus !== 1) return;
		const approver = frm.doc[`level_${frm.doc.current_level}_user`];
		if (frm.doc.status === "Pending Approval" && approver === frappe.session.user) {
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
		// approved: finance posts it (its Journal Entry), on the date it is booked
		// (who posts it: Payment Voucher Settings, sent with the form)
		if (frm.doc.status === "Approved" && frappe.user.has_role(frm.doc.__onload?.posting_roles || IMF_POSTING_ROLES)) {
			frm.page.set_primary_action(__("Post"), () =>
				frappe.prompt(
					{ fieldname: "posting_date", fieldtype: "Date", label: __("Posting Date"), reqd: 1, default: frm.doc.posting_date },
					({ posting_date }) =>
						frm.call("post", { posting_date }).then((r) => {
							frappe.show_alert({ message: __("Posted: {0}", [r.message]), indicator: "green" });
							frm.reload_doc();
						}),
					__("Post {0}", [frm.doc.name]),
					__("Post")
				)
			);
		}
	},

	// another direction: a reason of the other one cleared
	async direction(frm) {
		if (!frm.doc.reason) return;
		const { message } = await frappe.db.get_value("Payment Voucher Reason", frm.doc.reason, "direction");
		if (message?.direction && message.direction !== frm.doc.direction) frm.set_value("reason", null);
	},
	party_type(frm) {
		frm.set_value({ party: null, party_name: null });
	},
	party_name: imf_party_name,
});

frappe.ui.form.on("Administrative Payment Voucher Item", {
	amount: imf_voucher_total,
	items_remove: imf_voucher_total,
	items_add(frm, cdt, cdn) {
		// the cost center of the line above, else the user's default (frm._default_cost_center, e.g. their branch's)
		const rows = frm.doc.items || [];
		const above = rows.length > 1 ? rows[rows.length - 2].cost_center : null;
		const cost_center = above || frm._default_cost_center;
		if (cost_center) frappe.model.set_value(cdt, cdn, "cost_center", cost_center);
	},
});

// the party's name only when it is not its ID already (a supplier's, mostly)
function imf_party_name(frm) {
	frm.toggle_display("party_name", !!frm.doc.party_name && frm.doc.party_name !== frm.doc.party);
}

// the total as the server sets it, shown while editing
function imf_voucher_total(frm) {
	if (frm.doc.docstatus !== 0) return;
	frm.set_value("total", (frm.doc.items || []).reduce((sum, row) => sum + flt(row.amount), 0));
}
