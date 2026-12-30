// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

// Accrual Release Request: what is no longer owed of an accrual. What can be released is shown as the accrual is chosen; approved (or
// rejected) by the Approval Setting's Accrual Release Request line, which posts its journal.
frappe.ui.form.on("Accrual Release Request", {
	setup(frm) {
		frm.set_query("accrual_register", () => ({ filters: { docstatus: 1, status: ["in", ["Open", "Partially Settled"]] } }));
	},
	onload(frm) {
		for (const fieldname of ["level_1_approved_on", "level_2_approved_on", "level_3_approved_on", "rejected_on"]) {
			const df = frm.fields_dict[fieldname]?.df;
			if (df) Object.assign(df, { hide_timezone: 1, description: "" });
		}
		if (frm.is_new() && frm.doc.accrual_register) frm.trigger("accrual_register");
	},
	refresh(frm) {
		imf_approval_steps(frm);
		if (frm.doc.docstatus !== 1 || frm.doc.status !== "Pending Approval") return;
		if (frm.doc[`level_${frm.doc.current_level}_user`] !== frappe.session.user) return;
		frm.page.set_primary_action(__("Approve"), () =>
			frappe.confirm(__("Release {0} of {1}? Its journal is posted.", [format_currency(frm.doc.release_amount, null, 0), frm.doc.accrual_register]), () =>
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
	},
	async accrual_register(frm) {
		if (!frm.doc.accrual_register) return;
		const found = await frappe.xcall("imogi_finance.accrual.releasable", { register: frm.doc.accrual_register });
		await frm.set_value(found);
		if (!flt(frm.doc.release_amount)) await frm.set_value("release_amount", found.available_amount);
	},
});
