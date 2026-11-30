// Bukti Potong: made from the payments / invoices (imogi_finance/bukti_potong.py); the user fills in its number, date
// and file. Its indicator by its direction: In (from a customer) Menunggu Bupot / Bupot Diterima; Out (to a supplier)
// Belum Terbit / Bupot Terbit.
frappe.ui.form.on("Bukti Potong", {
	refresh(frm) {
		frm.disable_save_if_cancelled = true;
		if (frm.doc.status === "Cancelled") frm.set_read_only();
	},
});
