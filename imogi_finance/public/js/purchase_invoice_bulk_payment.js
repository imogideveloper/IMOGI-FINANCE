// Purchase Invoice list: "Buat 1 Payment Entry (Gabung)" - selects several
// Purchase Invoices and gets back ONE Payment Entry whose references table
// covers all of them, instead of making one separate Payment Entry per
// invoice. Only ever makes sense for a single Supplier (a Payment Entry has
// exactly one `party` field) - the server rejects a mixed-vendor selection
// outright rather than silently picking one or splitting the result.
//
// Wraps, never replaces: ERPNext's own purchase_invoice_list.js already sets
// frappe.listview_settings["Purchase Invoice"].onload for its own bulk
// actions - overwriting that outright would silently remove them.
const imf_pi_bulk_settings = (frappe.listview_settings["Purchase Invoice"] =
	frappe.listview_settings["Purchase Invoice"] || {});
const imf_pi_bulk_onload = imf_pi_bulk_settings.onload;
imf_pi_bulk_settings.onload = function (listview) {
	imf_pi_bulk_onload && imf_pi_bulk_onload(listview);

	listview.page.add_actions_menu_item(
		__("Buat 1 Payment Entry (Gabung)"),
		() => imf_bulk_create_payment_entry(listview),
		false
	);
};

function imf_bulk_create_payment_entry(listview) {
	const docs = listview.get_checked_items();
	if (!docs.length) {
		frappe.msgprint(__("Pilih minimal satu Purchase Invoice dulu."));
		return;
	}

	const suppliers = new Set(docs.map((d) => d.supplier));
	if (suppliers.size > 1) {
		frappe.msgprint({
			title: __("Supplier Berbeda"),
			indicator: "red",
			message: __(
				"Semua Purchase Invoice yang mau digabung jadi 1 Payment Entry harus dari Supplier yang sama. Supplier yang dipilih: {0}",
				[[...suppliers].join(", ")]
			),
		});
		return;
	}

	frappe.confirm(
		__("Gabung {0} Purchase Invoice ({1}) jadi 1 Payment Entry?", [docs.length, suppliers.values().next().value]),
		() => {
			frappe.call({
				method: "imogi_finance.purchase_bulk_actions.bulk_create_payment_entry",
				args: { purchase_invoices: docs.map((d) => d.name) },
				freeze: true,
				freeze_message: __("Membuat Payment Entry gabungan..."),
				callback: (r) => {
					if (r.message) {
						listview.clear_checked_items();
						frappe.set_route("Form", "Payment Entry", r.message);
					}
				},
			});
		}
	);
}
