// Predefined filters at the top of the list view's Filter popover (like Odoo's search filters):
// one click turns a filter on, a second click turns it off. Enabled per doctype through
// frappe.listview_settings:
//   quick_filters: [            groups, shown with a divider between them
//       {
//           exclusive: true,    optional: picking one item turns the others in the group off
//           items: [{ label, filters: [[fieldname, condition, value], ...] }, ...]
//       },
//   ]
// Turning an item on first drops any filter already set on its fields, so e.g. "disabled = 1"
// replaces the default "disabled = 0". The applied filters still show as regular filter rows.
(() => {
	const FilterGroup = frappe.ui.FilterGroup;
	if (!FilterGroup || FilterGroup.prototype._imf_quick_filters) return;
	FilterGroup.prototype._imf_quick_filters = true;

	const set_popover_events = FilterGroup.prototype.set_popover_events;
	FilterGroup.prototype.set_popover_events = function () {
		set_popover_events.call(this);
		// runs after Frappe's own handler, which sets this.wrapper on the first show
		this.filter_button.on("shown.bs.popover", () => {
			if (get_groups(this).length) render(this);
		});
	};

	function get_groups(group) {
		return group.base_list?.settings?.quick_filters || [];
	}

	function render(group) {
		let $section = group.wrapper.find(".at-quick-filters");
		if (!$section.length) {
			$section = $(`<div class="at-quick-filters"></div>`).prependTo(
				group.wrapper.find(".filter-area")
			);
			$section.on("click", ".at-quick-filter", (e) => {
				const { group: g, item: i } = $(e.currentTarget).data();
				toggle(group, get_groups(group)[g], get_groups(group)[g].items[i]);
			});
		}

		const applied = group.base_list.filter_area.get();
		$section.html(
			get_groups(group)
				.map(
					(g, gi) => `<div class="at-quick-filter-group">${g.items
						.map((item, ii) => {
							const active = is_active(applied, item);
							return `<button type="button" class="at-quick-filter ${active ? "at-active" : ""}"
								data-group="${gi}" data-item="${ii}">
								<span class="at-quick-filter-check">${active ? frappe.utils.icon("es-line-check", "sm") : ""}</span>
								${frappe.utils.escape_html(__(item.label))}
							</button>`;
						})
						.join("")}</div>`
				)
				.join("")
		);
	}

	function is_active(applied, item) {
		return item.filters.every(([fieldname, condition, value]) =>
			applied.some(
				(f) => f[1] === fieldname && f[2] === condition && String(f[3]) === String(value)
			)
		);
	}

	function toggle(group, quick_group, item) {
		const filter_area = group.base_list.filter_area;
		const turn_on = !is_active(filter_area.get(), item);

		const fieldnames = new Set(
			(turn_on && quick_group.exclusive ? quick_group.items : [item]).flatMap((i) =>
				i.filters.map((f) => f[0])
			)
		);
		remove_filters(group, fieldnames);

		let promise;
		if (turn_on) {
			group.toggle_empty_filters(false);
			promise = filter_area.add(item.filters.map((f) => [group.doctype, ...f]));
		} else {
			group.update_filters();
			group.on_change();
			promise = Promise.resolve();
		}
		promise.then(() => render(group));
	}

	function remove_filters(group, fieldnames) {
		const fields_dict = group.base_list.page.fields_dict;
		fieldnames.forEach((fieldname) => {
			// a standard filter (shown above the list) holds the value in the page field
			if (fieldname in fields_dict) fields_dict[fieldname].set_value("");
		});

		const dropped = group.filters.filter((f) => f.field && fieldnames.has(f.field.df.fieldname));
		dropped.forEach((f) => f.remove());
		group.filters = group.filters.filter((f) => !dropped.includes(f));
	}
})();
