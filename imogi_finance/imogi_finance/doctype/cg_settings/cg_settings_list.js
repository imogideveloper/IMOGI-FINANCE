// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

frappe.listview_settings["CG Settings"] = {
	master_figures: true,
	oto_reference: true,
	add_fields: ["enabled"],
	get_indicator: (doc) => (cint(doc.enabled) ? [__("Aktif"), "green", "enabled,=,1"] : [__("Nonaktif"), "gray", "enabled,<,1"]),
};
