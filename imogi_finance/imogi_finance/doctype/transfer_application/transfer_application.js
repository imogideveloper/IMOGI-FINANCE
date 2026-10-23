// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

// Transfer Application: its lines filled in from what they pay (the party, what is left to pay, the party's bank:
// imogi_finance/transfer_application.py); waiting for approval, its approver's Approve / Reject; approved, finance's
// Create Payment Entries (one per beneficiary, opened to be checked and submitted) and, with the settings' Export to
// Excel, the lines as a spreadsheet; its approval as steps (Approval tab).
frappe.ui.form.on("Transfer Application", {
	setup(frm) {
		frm.set_query("bank_account", () => ({ filters: { company: frm.doc.company, is_company_account: 1 } }));
		frm.set_query("cost_center", () => ({ filters: { company: frm.doc.company, is_group: 0 } }));
		frm.set_query("reference_name", "items", (doc, cdt, cdn) => {
			const row = locals[cdt][cdn];
			const filters = { docstatus: 1, company: doc.company };
			if (row.reference_doctype === "Purchase Invoice") filters.outstanding_amount = [">", 0];
			if (row.reference_doctype === "Expense Request") filters.status = "Invoiced";
			if (row.reference_doctype === "Purchase Order") filters.status = ["not in", ["Closed", "Completed"]];
			return { filters };
		});
	},
	onload(frm) {
		if (frm.is_new() && !frm.doc.bank_account) {
			frappe.db.get_single_value("Transfer Application Settings", "default_bank_account").then((account) => account && frm.set_value("bank_account", account));
		}
	},
	refresh(frm) {
		window.auto_trust?.align_label_column?.(frm);
		imf_approval_steps(frm);
		if (frm.doc.docstatus !== 1) return;
		const approver = frm.doc.status === "Pending Approval" && frm.doc[`level_${frm.doc.current_level}_user`] === frappe.session.user;
		if (approver) {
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
		const paying = ["Approved", "Partially Paid"].includes(frm.doc.status);
		if (paying && frappe.user.has_role(["Accounts Manager", "Accounts User", "System Manager"])) {
			frm.add_custom_button(__("Create Payment Entries"), () =>
				frm.call("create_payment_entries").then(({ message: names }) => {
					frm.reload_doc();
					if (!names?.length) return frappe.show_alert({ message: __("Every line has its payment already"), indicator: "blue" });
					frappe.show_alert({ message: __("{0} draft Payment Entries made: check and submit them", [names.length]), indicator: "green" });
					if (names.length === 1) frappe.set_route("Form", "Payment Entry", names[0]);
					else frappe.set_route("List", "Payment Entry", { transfer_application: frm.doc.name });
				})
			).addClass("btn-primary");
		}
		if (paying && frm.doc.__onload?.export) {
			frm.add_custom_button(__("Export to Excel"), () => imf_transfer_export(frm), __("View"));
		}
		if ((frm.doc.items || []).some((row) => row.payment_entry)) {
			frm.add_custom_button(__("Payment Entries"), () => frappe.set_route("List", "Payment Entry", { transfer_application: frm.doc.name }), __("View"));
		}
	},
});

frappe.ui.form.on("Transfer Application Item", {
	reference_doctype(frm, cdt, cdn) {
		frappe.model.set_value(cdt, cdn, "reference_name", "");
	},
	reference_name(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.reference_doctype || !row.reference_name) return;
		frappe
			.xcall("imogi_finance.transfer_application.reference_details", { doctype: row.reference_doctype, name: row.reference_name })
			.then((details) => {
				["party_type", "party", "party_name", "amount", "description", "bank", "account_no", "account_holder", "bank_branch"].forEach(
					(field) => details[field] !== undefined && frappe.model.set_value(cdt, cdn, field, details[field])
				);
				if (!frm.doc.cost_center && details.cost_center) frm.set_value("cost_center", details.cost_center);
				imf_transfer_total(frm);
			});
	},
	party(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.party || row.reference_name) return;
		frappe.xcall("imogi_finance.transfer_application.party_bank", { party_type: row.party_type, party: row.party }).then((bank) =>
			Object.entries(bank).forEach(([field, value]) => value && frappe.model.set_value(cdt, cdn, field, value))
		);
	},
	amount(frm) {
		imf_transfer_total(frm);
	},
	items_remove(frm) {
		imf_transfer_total(frm);
	},
});

function imf_transfer_total(frm) {
	frm.set_value("total", (frm.doc.items || []).reduce((sum, row) => sum + flt(row.amount), 0));
}

// the lines as a spreadsheet (CSV, Excel opens it): beneficiary, bank, account, holder, amount, what for
function imf_transfer_export(frm) {
	const rows = [[__("No"), __("Beneficiary"), __("Bank"), __("Account No."), __("Account Holder"), __("Branch"), __("Amount"), __("For")]];
	(frm.doc.items || []).forEach((row, i) =>
		rows.push([i + 1, row.party_name, row.bank, row.account_no, row.account_holder, row.bank_branch, flt(row.amount), row.description])
	);
	rows.push(["", __("Total"), "", "", "", "", flt(frm.doc.total), frm.doc.purpose]);
	frappe.tools.downloadify(rows, null, frm.doc.name);
}
