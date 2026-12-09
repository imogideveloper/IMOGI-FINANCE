// The approval of a purchase (Request for Quotation / Purchase Order / Supplier Quotation, see
// imogi_finance.purchase_approval), as the Expense Request's: the current approver's Approve / Reject, the
// status beside the title, and nothing to make from it (Purchase Order, receipt, invoice, payment) until
// approved. Loaded for each by doctype_js.
(() => {
	const METHOD = "imogi_finance.purchase_approval";
	const COLORS = { "Pending Approval": "orange", Rejected: "red" };

	for (const doctype of ["Request for Quotation", "Purchase Order", "Supplier Quotation"]) {
		if (frappe._imf_purchase_approval?.[doctype]) continue;
		(frappe._imf_purchase_approval ||= {})[doctype] = true;
		frappe.ui.form.on(doctype, {
			onload(frm) {
				// the approval times without Frappe's time zone note under them
				for (const fieldname of ["level_1_approved_on", "level_2_approved_on", "level_3_approved_on", "rejected_on"]) {
					const df = frm.fields_dict[fieldname]?.df;
					if (df) Object.assign(df, { hide_timezone: 1, description: "" });
				}
			},
			refresh(frm) {
				imf_approval_steps(frm);
				// after the other scripts' buttons (Auto Trust's), which may come a moment later
				setTimeout(() => show(frm), 0);
				after_erpnext_refresh(frm);
			},
		});
	}

	// and after ERPNext's own refresh (its controller's, run after every form script's, once their server calls
	// are back: the steps' among them), which adds the buttons again
	function after_erpnext_refresh(frm) {
		const cscript = frm.cscript;
		if (!cscript?.refresh || cscript._imf_after_refresh) return;
		cscript._imf_after_refresh = true;
		const refresh = cscript.refresh;
		cscript.refresh = function (...args) {
			const result = refresh.apply(this, args);
			show(frm);
			return result;
		};
	}

	function show(frm) {
		const status = frm.doc.approval_status;
		if (frm.doc.docstatus !== 1 || !COLORS[status]) return;
		frm.page.set_indicator(__(status), COLORS[status]);
		// not approved: nothing made from it
		frm.clear_custom_buttons();
		frm.page.clear_primary_action();
		const approver = frm.doc[`level_${frm.doc.current_level}_user`];
		if (status !== "Pending Approval" || approver !== frappe.session.user) return;
		frm.page.set_primary_action(__("Approve"), () =>
			frappe.confirm(__("Approve {0}?", [frm.doc.name]), () =>
				frappe.xcall(`${METHOD}.approve`, { doctype: frm.doctype, name: frm.doc.name }).then(() => frm.reload_doc())
			)
		);
		frm.add_custom_button(__("Reject"), () =>
			frappe.prompt(
				{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 },
				({ reason }) =>
					frappe.xcall(`${METHOD}.reject`, { doctype: frm.doctype, name: frm.doc.name, reason }).then(() => frm.reload_doc()),
				__("Reject {0}", [frm.doc.name]),
				__("Reject")
			)
		);
	}
})();
