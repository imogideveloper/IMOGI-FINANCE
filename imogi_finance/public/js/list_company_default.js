// Prefill the Company filter on list views with the default company (single-company convenience).
// Runs once per list open, only on a fresh/unfiltered route, and only when the doctype has a Company
// Link field. Respects filters the user came in with, and does not re-add a company filter the user
// cleared during the same visit.
(() => {
	const ListView = frappe.views.ListView;
	if (!ListView || ListView.prototype._imf_company_default) return;
	ListView.prototype._imf_company_default = true;

	function default_company() {
		return (
			(frappe.defaults.get_user_default && frappe.defaults.get_user_default("Company")) ||
			(frappe.defaults.get_default && frappe.defaults.get_default("company")) ||
			null
		);
	}

	const before_refresh = ListView.prototype.before_refresh;
	ListView.prototype.before_refresh = async function () {
		try {
			if (!this._imf_company_done) {
				this._imf_company_done = true;
				const company = default_company();
				const has_company_field =
					company &&
					this.meta &&
					(this.meta.fields || []).some(
						(f) => f.fieldname === "company" && f.fieldtype === "Link"
					);
				const fresh = !frappe.route_options && !window.location.search;
				if (has_company_field && fresh) {
					const area = this.filter_area;
					const already =
						area &&
						area.filter_list &&
						area.filter_list.get_filter &&
						area.filter_list.get_filter("company");
					const std = this.page && this.page.fields_dict && this.page.fields_dict.company;
					if (!already) {
						if (std && std.set_value) {
							await std.set_value(company);
						} else if (area && area.add) {
							await area.add([[this.doctype, "company", "=", company]]);
						}
					}
				}
			}
		} catch (e) {
			/* no-op */
		}
		return before_refresh.call(this);
	};
})();
