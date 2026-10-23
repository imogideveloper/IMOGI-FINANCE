// The print page's format chosen by the document, where one doctype has formats for different kinds of document
// (a Payment Entry: a receipt from a customer, "Bukti Penerimaan", the doctype's default; a payment out, the
// voucher "Payment Entry Imogi"). Frappe keeps the format of the document printed before (or the doctype's
// default): set here each time a document is shown. The print page's class is defined when the page first
// loads: wrapped then.
(() => {
	const FORMAT_FOR = {
		"Payment Entry": (doc) => (doc.payment_type === "Pay" ? "Payment Entry Imogi" : null),
	};

	function wrap(PrintView) {
		if (!PrintView || PrintView.prototype._at_format_by_doc) return PrintView;
		PrintView.prototype._at_format_by_doc = true;
		const set_default_print_format = PrintView.prototype.set_default_print_format;
		PrintView.prototype.set_default_print_format = function () {
			const format = this.frm?.doc && FORMAT_FOR[this.frm.doctype]?.(this.frm.doc);
			if (format && frappe.meta.get_print_formats(this.frm.doctype).includes(format)) {
				this.print_format_selector.empty();
				this.print_format_selector.val(format);
				return;
			}
			// another kind of document after one of ours: the doctype's default again, not ours kept
			if (FORMAT_FOR[this.frm?.doctype]) {
				this.print_format_selector.empty();
				this.print_format_selector.val(this.frm.meta.default_print_format || "");
				return;
			}
			return set_default_print_format.apply(this, arguments);
		};
		return PrintView;
	}

	frappe.provide("frappe.ui.form");
	let PrintView = wrap(frappe.ui.form.PrintView);
	Object.defineProperty(frappe.ui.form, "PrintView", {
		configurable: true,
		get: () => PrintView,
		set: (value) => (PrintView = wrap(value)),
	});
})();
