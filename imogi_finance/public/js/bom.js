// Copyright (c) 2026, Imogi and contributors
//
// Both Link fields on a BOM point at the same "Item" doctype with no filter by default,
// so an empty dropdown shows whatever was modified most recently - which, in practice, is
// as likely to be a raw material as a finished product. That's how a product ends up in
// "Item to Manufacture" empty while a component row holds a product code instead of an
// ingredient: nothing stopped either field from accepting the wrong kind of Item.
//
// Scoped by Item Group instead: "Item to Manufacture" picks from what a BOM can produce
// (Products, Sub Assemblies - a sub-assembly like LALAPAN is sold on its own AND used as
// an ingredient elsewhere, so it needs its own BOM too); each Components row picks from
// what a BOM can consume (Raw Material, Sub Assemblies - same reasoning, the other way).

frappe.ui.form.on("BOM", {
	onload(frm) {
		frm.set_query("item", () => ({
			filters: { item_group: ["in", ["Products", "Sub Assemblies"]] },
		}));
		frm.set_query("item_code", "items", () => ({
			filters: { item_group: ["in", ["Raw Material", "Sub Assemblies"]] },
		}));
	},
});
