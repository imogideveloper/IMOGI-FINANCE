// ERPNext's Journal Entry list, saying whether the bank has cleared each journal -- the same reading as
// the Payment Entry list's, off the same field. The Bank Reconciliation Tool writes `clearance_date` on
// whatever it matches, journals included, and clears it again when the match is undone.
//
// ERPNext's own pill here is the journal's voucher type, which is not a column anywhere else on this
// list, so it is kept for every journal this says nothing new about rather than thrown away.
const imf_je_settings = (frappe.listview_settings["Journal Entry"] = frappe.listview_settings["Journal Entry"] || {});
imf_je_settings.add_fields = [...new Set([...(imf_je_settings.add_fields || []), "clearance_date", "voucher_type"])];

// the kinds of journal that move money through a bank or cash account, and so are the ones a statement
// can be expected to clear
const IMF_JE_BANKABLE = ["Bank Entry", "Cash Entry", "Contra Entry"];

const imf_je_prior = imf_je_settings.get_indicator;
imf_je_settings.get_indicator = function (doc) {
	if (doc.docstatus === 1) {
		// a date here means a bank transaction accounted for it, whatever kind of journal it is
		if (doc.clearance_date) return [__("Reconciled"), "green", "clearance_date,is,set"];
		// the absence of one is only news for a journal that goes through the bank: an accrual, a
		// depreciation or an opening entry is never reconciled, and calling those "Unreconciled" for
		// ever would be a standing false alarm
		if (IMF_JE_BANKABLE.includes(doc.voucher_type))
			return [__("Unreconciled"), "orange", "clearance_date,is,not set"];
	}
	return imf_je_prior ? imf_je_prior(doc) : undefined;
};
