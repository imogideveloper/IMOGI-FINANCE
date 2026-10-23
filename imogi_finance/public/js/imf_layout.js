// Layout polish shared by Imogi Finance's own forms (ported from Auto Trust's desk theme, trimmed to what
// this app owns): one label column per form, and the totals under a table's Items in line with its Amount
// column. Needs form_utils.js (align_label_column / align_totals_under_column).

frappe.ui.form.on("Expense Request", {
	refresh(frm) {
		imogi_finance.align_label_column(frm);
		imogi_finance.align_totals_under_column(frm, [
			{ grid: "items", column: "amount", sections: ["summary_section"], raise_beside_footer: true, block: true },
		]);
	},
});

frappe.ui.form.on("Administrative Payment Voucher", {
	refresh(frm) {
		imogi_finance.align_label_column(frm);
		imogi_finance.align_totals_under_column(frm, [
			{ grid: "items", column: "amount", sections: ["summary_section"], raise_beside_footer: true, block: true },
		]);
	},
});

frappe.ui.form.on("Tax Invoice OCR Upload", {
	refresh(frm) {
		imogi_finance.align_label_column(frm);
	},
});

// Purchase Invoice: the header, Taxes section, items and totals as the Expense Request's; a label column
// per tab (the Terms / Address tabs' long labels would otherwise narrow the header's inputs).
frappe.ui.form.on("Purchase Invoice", {
	refresh(frm) {
		imogi_finance.align_label_column(frm, { per_tab: true });
		imogi_finance.align_totals_under_column(frm, [
			{
				grid: "items",
				column: "amount",
				sections: ["section_break_26", "totals", "totals_section", "section_break_ttrv"],
				raise_beside_footer: true,
				block: true,
			},
		]);
	},
});
