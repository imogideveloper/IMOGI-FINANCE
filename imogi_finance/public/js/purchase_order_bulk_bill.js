// Purchase Order list: "Buat 1 Bill (Gabung)" - selects several Purchase
// Orders and gets back ONE Purchase Invoice carrying every one of their
// items, instead of ERPNext's own built-in bulk "Purchase Invoice" action
// (the one already in this list's own Actions menu), which creates one
// separate Purchase Invoice PER selected row. Only ever makes sense for a
// single Supplier - the server rejects a mixed-vendor selection outright
// rather than silently picking one or splitting the result.
//
// Wraps, never replaces: ERPNext's own purchase_order_list.js already sets
// frappe.listview_settings["Purchase Order"].onload to add its own bulk
// actions (Close/Reopen/Purchase Invoice/Purchase Receipt/Advance Payment) -
// overwriting that outright would silently remove every one of those.
const imf_po_bulk_settings = (frappe.listview_settings["Purchase Order"] =
	frappe.listview_settings["Purchase Order"] || {});
const imf_po_bulk_onload = imf_po_bulk_settings.onload;
imf_po_bulk_settings.onload = function (listview) {
	imf_po_bulk_onload && imf_po_bulk_onload(listview);

	listview.page.add_actions_menu_item(
		__("Buat 1 Bill (Gabung)"),
		() => imf_bulk_create_purchase_invoice(listview),
		false
	);
};

function imf_bulk_create_purchase_invoice(listview) {
	const docs = listview.get_checked_items();
	if (!docs.length) {
		frappe.msgprint(__("Pilih minimal satu Purchase Order dulu."));
		return;
	}

	const suppliers = new Set(docs.map((d) => d.supplier));
	if (suppliers.size > 1) {
		frappe.msgprint({
			title: __("Supplier Berbeda"),
			indicator: "red",
			message: __(
				"Semua Purchase Order yang mau digabung jadi 1 Bill harus dari Supplier yang sama. Supplier yang dipilih: {0}",
				[[...suppliers].join(", ")]
			),
		});
		return;
	}

	frappe.confirm(
		__("Gabung {0} Purchase Order ({1}) jadi 1 Purchase Invoice?", [docs.length, suppliers.values().next().value]),
		() => {
			frappe.call({
				method: "imogi_finance.purchase_bulk_actions.bulk_create_purchase_invoice",
				args: { purchase_orders: docs.map((d) => d.name) },
				freeze: true,
				freeze_message: __("Membuat Purchase Invoice gabungan..."),
				callback: (r) => {
					if (r.message) {
						listview.clear_checked_items();
						frappe.set_route("Form", "Purchase Invoice", r.message);
					}
				},
			});
		}
	);
}
