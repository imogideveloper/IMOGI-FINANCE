// ERPNext's Purchase Order list, saying what the form already says: an order still waiting on its
// approvers is "Pending Approval" here too, not "To Receive and Bill".
//
// The two readings come from two different fields. ERPNext's status is about fulfilment -- how much of
// the order has been received and billed -- and it is set the moment the order is submitted, because
// submitting is what starts fulfilment as far as ERPNext is concerned. The approval (purchase_approval.py)
// happens AFTER the submit and lives in its own field, approval_status, which the form indicator shows
// (public/js/purchase_approval.js) and the list did not.
//
// So the list read "To Receive and Bill" on an order nothing may be received or billed against --
// check_purchase_order() refuses the receipt and the invoice outright. Only the two states that stop
// the order are shown here; once approved, the fulfilment status is the useful news again and
// ERPNext's own indicator comes back.
const imf_po_settings = (frappe.listview_settings["Purchase Order"] =
	frappe.listview_settings["Purchase Order"] || {});
imf_po_settings.add_fields = [...new Set([...(imf_po_settings.add_fields || []), "approval_status"])];

const IMF_PO_APPROVAL = { "Pending Approval": "orange", Rejected: "red" };

const imf_po_prior = imf_po_settings.get_indicator;
imf_po_settings.get_indicator = function (doc) {
	// a draft is a draft, and a cancelled order is past approving
	if (doc.docstatus === 1 && IMF_PO_APPROVAL[doc.approval_status]) {
		return [
			__(doc.approval_status),
			IMF_PO_APPROVAL[doc.approval_status],
			`approval_status,=,${doc.approval_status}`,
		];
	}
	return imf_po_prior ? imf_po_prior(doc) : undefined;
};
