// What the Expense Request and the Payment Voucher show alike (loaded by doctype_js before their own script):
// their amounts in whole rupiah, and their number as the breadcrumb's last crumb.

// the Currency fields of these doctypes (and their lines) rounded, without ",00"
window.imf_whole_rupiah = (() => {
	const doctypes = new Set();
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
