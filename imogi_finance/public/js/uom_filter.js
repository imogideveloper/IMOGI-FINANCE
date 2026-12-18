// Copyright (c) 2026, Imogi Indonesia and contributors
// The unit field offers only what the item has a conversion for.
//
// It used to offer every unit in the system -- 453 of them on rcm -- so "PACK 40 GRAM" sat one line
// away from the "40 GRAM" the item actually had, reading almost the same. Picking the wrong one
// cost 1.560 grams of stock without a word of warning, because ERPNext treats a unit it has no
// conversion for as though it were the stock unit.
//
// uom_guard.py still refuses such a line on save. That is the backstop for everything that does not
// go through this field -- the API, an import, a script. This is for the person typing.

const IMF_UOM_DOCTYPES = [
	"Purchase Order",
	"Purchase Receipt",
	"Purchase Invoice",
	"Material Request",
	"Stock Entry",
];

IMF_UOM_DOCTYPES.forEach((doctype) => {
	frappe.ui.form.on(doctype, {
		onload(frm) {
			imf_uom_filter(frm);
		},
	});
});

function imf_uom_filter(frm) {
	if (frm.__imf_uom_filtered || !frm.fields_dict?.items) return;
	frm.__imf_uom_filtered = true;

	// the grid form: field name first, then the table it sits in
	frm.set_query("uom", "items", (doc, cdt, cdn) => {
		const row = locals[cdt]?.[cdn];
		// no item chosen yet: leave the field alone rather than offering an empty list
		if (!row?.item_code) return {};
		return {
			query: "imogi_finance.uom_guard.item_uoms",
			filters: { item_code: row.item_code },
		};
	});
}
