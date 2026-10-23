// ERPNext's Bank Account (the company's own): one label column for the whole form, every section's inputs at the same x
frappe.ui.form.on("Bank Account", {
	refresh(frm) {
		window.auto_trust?.align_label_column?.(frm);
	},
});
