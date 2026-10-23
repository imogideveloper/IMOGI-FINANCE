// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

frappe.ui.form.on("Payment Voucher Reason", {
	refresh(frm) {
		// one label column for the form (the site's forms, auto_trust)
		window.auto_trust?.align_label_column?.(frm);
	},
});
