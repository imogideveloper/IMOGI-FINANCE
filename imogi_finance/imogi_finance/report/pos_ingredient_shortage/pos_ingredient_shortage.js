// Copyright (c) 2026, Imogi and contributors
//
// A tree, not a flat list: the menu is the question an outlet asks ("what is about to run out?") and
// the ingredients are the answer, so the answer is folded away until asked for.

// A whole number is written whole: 1 porsi is "1", not "1,000".
//
// Frappe already does this -- its Float formatter drops the decimals of a value that has none
// ("show 1.000000 as 1", formatters.js) -- but a query report asks for the opposite: query_report.js
// formats every cell with `always_show_decimals: true`, which is the one flag that switches that rule
// off. So these columns are formatted by the same call without it, rather than by a second rounding
// rule invented here. A real fraction keeps its decimals: an ingredient can genuinely be 0,075 kg.
const IMF_PLAIN_NUMBERS = ["servings", "stock", "need"];

frappe.query_reports["POS Ingredient Shortage"] = {
	tree: true,
	name_field: "item",
	parent_field: "parent_item",
	initial_depth: 0,

	filters: [
		{
			fieldname: "pos_profile",
			label: __("POS Profile"),
			fieldtype: "Link",
			options: "POS Profile",
			// the profile knows its outlet warehouse and which items it sells; picking one is
			// normally all an outlet needs to do
			on_change: function () {
				const profile = frappe.query_report.get_filter_value("pos_profile");
				if (!profile) return;
				frappe.db.get_value("POS Profile", profile, "warehouse").then((r) => {
					if (r && r.message && r.message.warehouse) {
						frappe.query_report.set_filter_value("warehouse", r.message.warehouse);
					}
				});
			},
		},
		{
			fieldname: "warehouse",
			label: __("Gudang"),
			fieldtype: "Link",
			options: "Warehouse",
		},
		{
			fieldname: "max_servings",
			label: __("Tampilkan menu di bawah"),
			fieldtype: "Int",
			default: 5,
			description: __("Porsi. Menu yang masih cukup untuk lebih dari ini tidak ditampilkan."),
		},
		{
			fieldname: "per_menu",
			label: __("Bahan ditampilkan per menu"),
			fieldtype: "Int",
			default: 5,
			description: __("Diurutkan dari yang paling menipis."),
		},
	],

	formatter: function (value, row, column, data, default_formatter) {
		value = IMF_PLAIN_NUMBERS.includes(column.fieldname)
			? frappe.format(value, column, { for_print: false }, data)
			: default_formatter(value, row, column, data);
		if (!data) return value;

		const is_menu = !data.indent;

		// the dish itself carries the decision; the ingredients under it are the working
		if (is_menu && (column.fieldname === "item" || column.fieldname === "item_name")) {
			value = `<span style="font-weight: 600">${value}</span>`;
		}

		if (column.fieldname === "servings") {
			if (data.servings < 1) {
				// already unsellable, not merely low
				value = `<span style="color: var(--red-500, #c0392b); font-weight: ${
					is_menu ? 700 : 600
				}">${value}</span>`;
			} else if (is_menu) {
				value = `<span style="font-weight: 600">${value}</span>`;
			}
		}

		// the tightest ingredient is the reason its menu is listed: mark it, the rest are next in line
		if (!is_menu && column.fieldname === "item_name" && data.is_cause) {
			value += ` <span style="color: var(--red-500, #c0392b); font-size: 11px">${__(
				"penyebab"
			)}</span>`;
		}

		return value;
	},
};
