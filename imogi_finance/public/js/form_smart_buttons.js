// Smart buttons on every business form (right end of the tab bar, see imogi_finance.set_smart_buttons): one per
// Connections tab doctype that has documents, in the tab's order, each opening its list with the same
// filter as the Connections tab. Frappe only counts the connections once that tab is scrolled into
// view; here they are counted on every refresh so the buttons show right away.
(() => {
	const Dashboard = frappe.ui.form.Dashboard;
	if (!Dashboard || Dashboard.prototype._imf_smart_buttons) return;
	Dashboard.prototype._imf_smart_buttons = true;

	// shorter labels / icons for the common ones (the rest: the doctype's name, no icon)
	const LOOKS = {
		"Delivery Note": { icon: "truck" },
		"Sales Invoice": { label: "Invoice", icon: "file-text" },
		"Payment Entry": { label: "Payment", icon: "wallet" },
	};

	// the system's settings (Company, Department, Branch, Letter Head, User, ...): their connections are every
	// document of the company, not this form's business: no buttons there
	const SETTINGS_MODULES = ["Setup", "Core", "Desk", "Email", "Custom"];

	const after_refresh = Dashboard.prototype.after_refresh;
	Dashboard.prototype.after_refresh = function () {
		after_refresh.call(this);
		const frm = this.frm;
		// another document in the same form: its buttons are not this one's
		if (frm._at_smart_buttons_doc !== frm.docname) {
			frm._at_smart_buttons_doc = frm.docname;
			imogi_finance.set_smart_buttons(frm, []);
		}
		// as Dashboard.refresh: no Connections tab for new documents or a docstatus it isn't shown for; none on a
		// settings form
		if (SETTINGS_MODULES.includes(frappe.get_meta(frm.doctype)?.module) || frm.is_new() || !this.data || (this.data.docstatus && frm.doc.docstatus !== this.data.docstatus)) {
			imogi_finance.set_smart_buttons(frm, []);
			return;
		}
		this.set_open_count();
	};

	const update_badges = Dashboard.prototype.update_badges;
	Dashboard.prototype.update_badges = function (count) {
		update_badges.call(this, count);
		if (SETTINGS_MODULES.includes(frappe.get_meta(this.frm.doctype)?.module)) return;
		const found = {};
		for (const d of [...(count.external_links_found || []), ...(count.internal_links_found || [])]) {
			if (d.count) found[d.doctype] = d;
		}
		const doctypes = (this.data.transactions || []).flatMap((group) => group.items);
		imogi_finance.set_smart_buttons(
			this.frm,
			[...new Set(doctypes)]
				.filter((doctype) => found[doctype])
				.map((doctype) => ({
					label: LOOKS[doctype]?.label || doctype,
					icon: LOOKS[doctype]?.icon,
					count: found[doctype].count,
					// Connections tab's own click: its filter, or the names of an internal link
					click: () =>
						this.open_document_list(
							$("<div>").attr({
								"data-doctype": doctype,
								"data-names": (found[doctype].names || []).join(",") || null,
							})
						),
				}))
		);
	};
})();
