// ERPNext's Bank Transaction, as the other Cash & Bank forms: one label column for the whole form (every section's
// inputs at the same x), the amounts whole rupiah, the transaction's own number in the breadcrumb (its title is the
// bank account, the same on every line)
frappe.ui.form.on("Bank Transaction", {
	setup() {
		imf_whole_rupiah("Bank Transaction", "Bank Transaction Payments");
	},
	refresh(frm) {
		window.auto_trust?.align_label_column?.(frm);
		if (frm.is_new()) return;
		setTimeout(() => {
			const crumb = document.querySelector(".navbar-breadcrumbs .title-text-form");
			if (crumb && frm.doc.name === cur_frm?.doc?.name) crumb.textContent = frm.doc.name.replace(/^ACC-/, "");
		}, 0);
	},
});
