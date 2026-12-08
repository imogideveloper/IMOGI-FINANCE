// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

frappe.query_reports["Raw Material Purchase UOM"] = {
	filters: [
		{ fieldname: "item_code", label: __("Item"), fieldtype: "Link", options: "Item" },
		{ fieldname: "stock_uom", label: __("Stock UOM"), fieldtype: "Link", options: "UOM" },
		{
			fieldname: "only_unmapped",
			label: __("Hanya yang belum punya opsi beli"),
			fieldtype: "Check",
		},
	],
};
