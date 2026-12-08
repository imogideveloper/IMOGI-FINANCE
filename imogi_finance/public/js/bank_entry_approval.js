// The approval of a Bank Entry journal (see imogi_finance.bank_entry_approval), as the Expense Request's -
// except that this one is approved while the journal is still a draft: it is the submit that posts the
// General Ledger, so the submit is what waits for the approvers. The current approver gets Approve /
// Reject, everyone else gets no Submit button until it is approved.
(() => {
	const METHOD = "imogi_finance.bank_entry_approval";
	const COLORS = { "Pending Approval": "orange", Rejected: "red" };

	frappe.ui.form.on("Journal Entry", {
		onload(frm) {
			// the approval times without Frappe's time zone note under them
			for (const fieldname of ["level_1_approved_on", "level_2_approved_on", "level_3_approved_on", "rejected_on"]) {
				const df = frm.fields_dict[fieldname]?.df;
				if (df) Object.assign(df, { hide_timezone: 1, description: "" });
			}
		},
		refresh(frm) {
			imf_approval_steps(frm);
			// after the other scripts' buttons, which may come a moment later
			setTimeout(() => show(frm), 0);
			after_erpnext_refresh(frm);
		},
	});

	// and after ERPNext's own refresh (run after every form script's, once their server calls are back),
	// which puts the Submit button back
	function after_erpnext_refresh(frm) {
		const cscript = frm.cscript;
		if (!cscript?.refresh || cscript._imf_bank_approval) return;
		cscript._imf_bank_approval = true;
		const refresh = cscript.refresh;
		cscript.refresh = function (...args) {
			const result = refresh.apply(this, args);
			show(frm);
			return result;
		};
	}

	// the same test the server makes (bank_entry_approval.applies): a Bank Entry journal is only a
	// payroll payment when its lines point back at a Payroll Entry. Without this the Submit button
	// would stay hidden on a reconciliation journal that the server is perfectly willing to submit.
	function is_payroll_payment(doc) {
		return (
			doc.voucher_type === "Bank Entry" &&
			(doc.accounts || []).some((row) => row.reference_type === "Payroll Entry" && row.reference_name)
		);
	}

	function show(frm) {
		if (!is_payroll_payment(frm.doc)) return;
		const status = frm.doc.approval_status;
		// the approval lives on the draft; once submitted there is nothing left to show
		if (frm.doc.docstatus !== 0 || !COLORS[status]) return;
		frm.page.set_indicator(__(status), COLORS[status]);
		// unsaved: Save is the primary action and stays
		if (frm.is_dirty() || frm.doc.__islocal) return;
		// not approved: not submitted
		frm.page.clear_primary_action();
		const approver = frm.doc[`level_${frm.doc.current_level}_user`];
		if (status !== "Pending Approval" || approver !== frappe.session.user) return;
		frm.page.set_primary_action(__("Approve"), () =>
			frappe.confirm(__("Approve {0}?", [frm.doc.name]), () =>
				frappe.xcall(`${METHOD}.approve`, { name: frm.doc.name }).then(() => frm.reload_doc())
			)
		);
		frm.add_custom_button(__("Reject"), () =>
			frappe.prompt(
				{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 },
				({ reason }) =>
					frappe.xcall(`${METHOD}.reject`, { name: frm.doc.name, reason }).then(() => frm.reload_doc()),
				__("Reject {0}", [frm.doc.name]),
				__("Reject")
			)
		);
	}
})();
