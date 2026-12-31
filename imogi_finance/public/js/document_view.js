// What the Expense Request and the Payment Voucher show alike (loaded by doctype_js before their own script):
// their amounts in whole rupiah, and their number as the breadcrumb's last crumb.

// the Currency fields of these doctypes (and their lines) rounded, without ",00"
window.imf_whole_rupiah = (() => {
	// (kept with the formatter: this file runs again with each doctype that loads it, and only the first one's were rounded)
	const doctypes = (frappe.form.formatters._imf_whole_doctypes ??= new Set());
	return (...names) => {
		names.forEach((name) => doctypes.add(name));
		if (frappe.form.formatters._imf_whole) return;
		frappe.form.formatters._imf_whole = true;
		const base = frappe.form.formatters.Currency;
		frappe.form.formatters.Currency = function (value, docfield, options, doc) {
			if (!doctypes.has(docfield?.parent) || value == null || value === "") {
				return base.call(this, value, docfield, options, doc);
			}
			return String(base.call(this, Math.round(flt(value)), docfield, options, doc)).replace(/,00(?=\D*$)/, "");
		};
	};
})();

// the document's number as the last crumb (its title field, e.g. the supplier or reason, on hover); after
// Frappe's own, which sets the title
window.imf_number_title = (frm, detail) => {
	if (frm.is_new()) return;
	setTimeout(() => {
		const crumb = document.querySelector(".navbar-breadcrumbs .title-text-form");
		if (!crumb || frm.doc.name !== cur_frm?.doc?.name) return;
		if (crumb.textContent !== frm.doc.name) {
			crumb.textContent = frm.doc.name;
			crumb.title = detail ? `${frm.doc.name} · ${detail}` : frm.doc.name;
		}
	}, 0);
};

// a Customer Guarantee or its clearing on a closed day: Reverse where Cancel is (cg_special.py)
window.imf_cg_reverse = (frm) => {
	if (!frappe.perm.has_perm(frm.doctype, 0, "cancel", frm.doc)) return;
	const ask = () =>
		frappe.prompt(
			{
				fieldname: "reason",
				fieldtype: "Small Text",
				label: __("Reason"),
				description: __("Tanggal dokumen ini sudah ditutup, jadi koreksinya dicatat dengan jurnal pembalik hari ini."),
				reqd: 1,
			},
			({ reason }) => frm.call("reverse", { reason }).then(() => frm.reload_doc()),
			__("Reverse {0}", [frm.doc.name]),
			__("Reverse")
		);
	// (after Frappe's own, which puts Cancel there)
	setTimeout(() => frm.doc.name === cur_frm?.doc?.name && frm.page.set_secondary_action(__("Reverse"), ask), 0);
};
