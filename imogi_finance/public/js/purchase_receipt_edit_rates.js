// Purchase Receipt: "Edit Harga" - corrects an already-submitted receipt's item rates. ERPNext has no
// "Update Items" for Purchase Receipt (only Purchase Order / Sales Order); the only sanctioned way to
// change a rate once submitted is cancel + amend, which imogi_finance.purchase_receipt_edit.edit_rates
// does under the hood (the server blocks it once a Purchase Invoice already exists against this receipt).
frappe.ui.form.on("Purchase Receipt", {
	refresh(frm) {
		if (frm.doc.docstatus !== 1) return;
		frappe.call({
			method: "imogi_finance.purchase_receipt_edit.has_linked_purchase_invoice",
			args: { purchase_receipt: frm.doc.name },
			callback: (r) => {
				// stale response (the user already navigated elsewhere by the time this returns)
				if (cur_frm !== frm || r.message) return;
				frm.add_custom_button(__("Edit Harga"), () => imf_show_pr_edit_rates_dialog(frm));
			},
		});
	},
});

function imf_show_pr_edit_rates_dialog(frm) {
	const dialog = new frappe.ui.Dialog({
		title: __("Edit Harga Purchase Receipt"),
		fields: [
			{
				fieldtype: "HTML",
				fieldname: "warning",
				options: `<div class="text-muted" style="margin-bottom: 10px;">${__(
					"Purchase Receipt ini akan di-cancel lalu diganti dengan versi amendment yang harganya sudah dikoreksi, lalu otomatis disubmit lagi. Tidak bisa dilakukan kalau sudah ada Purchase Invoice dari receipt ini."
				)}</div>`,
			},
			{
				fieldtype: "Table",
				fieldname: "items",
				cannot_add_rows: true,
				cannot_delete_rows: true,
				in_place_edit: false,
				data: frm.doc.items.map((row) => ({
					idx: row.idx,
					item_code: row.item_code,
					qty: row.qty,
					rate: row.rate,
				})),
				fields: [
					{ fieldname: "item_code", label: __("Item"), fieldtype: "Data", read_only: 1, in_list_view: 1, columns: 5 },
					{ fieldname: "qty", label: __("Qty"), fieldtype: "Float", read_only: 1, in_list_view: 1, columns: 2 },
					{ fieldname: "rate", label: __("Rate Baru"), fieldtype: "Currency", in_list_view: 1, columns: 3 },
					{ fieldname: "idx", fieldtype: "Int", hidden: 1 },
				],
			},
		],
		primary_action_label: __("Simpan & Submit Ulang"),
		primary_action(values) {
			frappe.confirm(
				__(
					"Yakin? Purchase Receipt ini akan di-cancel dan diganti dengan versi baru yang harganya sudah dikoreksi."
				),
				() => {
					frappe.call({
						method: "imogi_finance.purchase_receipt_edit.edit_rates",
						args: {
							purchase_receipt: frm.doc.name,
							items: values.items.map((row) => ({ idx: row.idx, rate: row.rate })),
						},
						freeze: true,
						freeze_message: __("Mengoreksi harga..."),
						callback: (r) => {
							if (r.message) {
								dialog.hide();
								frappe.set_route("Form", "Purchase Receipt", r.message);
							}
						},
					});
				}
			);
		},
	});
	dialog.show();
}
