// Copyright (c) 2026, Imogi and contributors
//
// Every transaction grid's "Item Code" column shows the code (e.g. "BBK-013"), not the
// item's name - item_name is a plain sibling field on the same row (auto-filled whenever
// item_code is set), just not what the column renders. frappe.format() checks df.formatter
// before falling back to the type's default (see frappe/form/formatters.js), and
// Grid.update_docfield_property() mutates the shared docfield object every row reads from
// - including rows added later - so setting one custom formatter per grid is enough.
//
// Applies to any child-table grid with both an item_code (Link to Item) and an item_name
// column, on any doctype - not just one transaction type.

const imf_flag = "__imf_item_code_formatter_set";

frappe.ui.form.on("*", {
	refresh(frm) {
		if (!frm.fields_dict) return;

		Object.keys(frm.fields_dict).forEach((fieldname) => {
			const field = frm.fields_dict[fieldname];
			const grid = field && field.grid;
			if (!grid || !grid.docfields || grid[imf_flag]) return;

			const item_code_df = grid.docfields.find(
				(df) => df.fieldname === "item_code" && df.fieldtype === "Link" && df.options === "Item"
			);
			const has_item_name = grid.docfields.some((df) => df.fieldname === "item_name");
			if (!item_code_df || !has_item_name) return;

			grid[imf_flag] = true;
			// label drives both the column header and the empty-cell placeholder ("Enter
			// {label}") - without this a blank new row still read "Item Code" until filled
			grid.update_docfield_property("item_code", "label", __("Item Name"));
			grid.update_docfield_property("item_code", "formatter", (value, df, options, doc) => {
				if (!value || (options && options.only_value)) return value;
				const item_name = doc && doc.item_name;
				if (!item_name || item_name === value) return value;
				return `<span title="${frappe.utils.escape_html(value)}">${frappe.utils.escape_html(
					item_name
				)}</span>`;
			});
			grid.refresh();
		});
	},
});
