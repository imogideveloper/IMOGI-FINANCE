// A submitted Sales Invoice with something to pay, or Sales Order not fully billed: Create > Customer Receipt, a
// kuitansi tagihan billing it (imogi_finance/customer_receipt.py make_receipt), opened to be checked and issued; an
// invoice's Create > Payment Letter, its letter asking the customer to transfer (the Payment Letter print); its
// receipts listed under View.
;["Sales Invoice", "Sales Order"].forEach((doctype) => {
	frappe.ui.form.on(doctype, {
		refresh(frm) {
			if (frm.doc.docstatus !== 1) return;
			const open = doctype === "Sales Invoice" ? flt(frm.doc.outstanding_amount) > 0 : flt(frm.doc.per_billed) < 100 && frm.doc.status !== "Closed";
			if (open) {
				frm.add_custom_button(
					__("Customer Receipt"),
					() =>
						frappe
							.xcall("imogi_finance.customer_receipt.make_receipt", { source_doctype: doctype, source_name: frm.doc.name })
							.then((doc) => {
								frappe.model.sync(doc);
								frappe.set_route("Form", doc.doctype, doc.name);
							}),
					__("Create")
				);
			}
			// (its payment letter to the customer: the Payment Letter print, Letter Template's wording)
			if (doctype === "Sales Invoice" && open) {
				frm.add_custom_button(__("Payment Letter"), () => imf_payment_letter(frm), __("Create"));
			}
			frm.add_custom_button(
				__("Customer Receipts"),
				() => frappe.set_route("List", "Customer Receipt", { customer: frm.doc.customer }),
				__("View")
			);
		},
	});
});

function imf_payment_letter(frm) {
	const url = `/printview?doctype=${encodeURIComponent(frm.doctype)}&name=${encodeURIComponent(frm.doc.name)}&format=${encodeURIComponent("Payment Letter")}&no_letterhead=1&trigger_print=0`;
	window.open(url, "_blank");
}
