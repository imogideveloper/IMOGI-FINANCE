// Filters that hold only for the visit that set them, e.g. a form's smart button opening the list of its
// documents. Frappe saves the list's filters in the user settings and keeps them on the open list, so the
// next visit from the sidebar would still show one order's / invoice's documents only. Per doctype through
// frappe.listview_settings:
//   transient_filters: [fieldname, ...]   dropped when the list is shown without filters in its route
//                                          (kept when opened with them, on reload and when coming back)
(() => {
	const ListView = frappe.views.ListView;
	if (!ListView || ListView.prototype._imf_transient_filters) return;
	ListView.prototype._imf_transient_filters = true;

	const before_refresh = ListView.prototype.before_refresh;
	ListView.prototype.before_refresh = async function () {
		const fieldnames = this.settings?.transient_filters || [];
		const area = this.filter_area;
		if (fieldnames.length && area && !frappe.route_options && !window.location.search) {
			for (const fieldname of fieldnames) {
				const field = this.page.fields_dict[fieldname];
				if (field?.get_value()) await field.set_value("");
				area.filter_list.get_filter(fieldname)?.remove();
			}
		}
		return before_refresh.call(this);
	};
})();
