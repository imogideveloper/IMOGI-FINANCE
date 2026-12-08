// ERPNext's Payment Entry list, saying whether the bank has cleared each payment.
//
// ERPNext already records that: the Bank Reconciliation Tool writes `clearance_date` on a payment once a
// bank transaction accounts for it in full, and clears the field again when that match is undone
// (bank_transaction.clear_linked_payment_entry). The list never showed it, so "what is still to be
// reconciled" could only be answered by opening payments one at a time -- while the Status column spent
// its width repeating "Submitted", which is true of almost every row and therefore says nothing.
//
// Draft and Cancelled keep their own wording: only a submitted payment is one the bank can clear.
// Clicking either pill filters the list down to it.
const imf_pe_settings = (frappe.listview_settings["Payment Entry"] = frappe.listview_settings["Payment Entry"] || {});
imf_pe_settings.add_fields = [...new Set([...(imf_pe_settings.add_fields || []), "clearance_date"])];

// ERPNext calls the field "Paid Amount", which the payment form needs; on a list where every row is a
// payment the word "Paid" is just the column saying what the list is. Renamed here and nowhere else.
const imf_pe_onload = imf_pe_settings.onload;
imf_pe_settings.onload = function (listview) {
	imf_pe_onload && imf_pe_onload(listview);
	imf_pe_amount_header(listview);
	if (!imf_pe_settings._imf_header) {
		imf_pe_settings._imf_header = true;
		const refresh = imf_pe_settings.refresh;
		imf_pe_settings.refresh = (view) => {
			refresh && refresh(view);
			imf_pe_amount_header(view);
		};
	}
};

function imf_pe_amount_header(listview) {
	listview.$result?.find(".list-row-head [data-sort-by='paid_amount']").text(__("Amount"));
}

imf_pe_settings.get_indicator = function (doc) {
	if (doc.docstatus === 2) return [__("Cancelled"), "red", "docstatus,=,2"];
	if (doc.docstatus === 0) return [__("Draft"), "gray", "docstatus,=,0"];
	return doc.clearance_date
		? [__("Reconciled"), "green", "clearance_date,is,set"]
		: [__("Unreconciled"), "orange", "clearance_date,is,not set"];
};
