// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

frappe.ui.form.on("Tax Invoice OCR Settings", {
	refresh(frm) {
		add_styles();
		// one label column for every section (the site's forms, auto_trust)
		window.auto_trust?.align_label_column?.(frm);
	},
	test_connection(frm) {
		if (frm.is_dirty()) {
			frappe.msgprint(__("Save the settings first."));
			return;
		}
		frappe
			.call({ method: "imogi_finance.tax_invoice_ocr.test_connection", freeze: true })
			.then((r) => frappe.msgprint({ message: r.message, indicator: "green", title: __("Google Vision") }));
	},
});

// One column per section, each input box as wide as what it holds (the key file and the endpoint whole, numbers
// short; its description under it on one line); Test Connection under the Google Vision inputs, where they start (the shared label column)
function add_styles() {
	if (document.getElementById("imf-settings-styles")) return;
	const route = '[data-page-route="Tax Invoice OCR Settings"]';
	const width = (fieldnames, px) =>
		`${route} .frappe-control:is(${fieldnames.map((f) => `[data-fieldname="${f}"]`).join(", ")}) :is(.control-input, .attached-file) { max-width: ${px}px; }`;
	$(`<style id="imf-settings-styles">
		${width(["google_vision_service_account_file", "google_vision_endpoint"], 560)}
		${width(["ocr_provider"], 300)}
		${width(["max_ppn_rounding"], 200)}
		${width(["ocr_file_max_mb", "ocr_language", "ocr_max_pages"], 120)}
		${route} .frappe-control[data-fieldname="test_connection"] {
			padding-left: calc(var(--at-label-width, 0px) + 12px);
		}
		${route} .frappe-control[data-fieldname="test_connection"] .btn {
			height: 28px;
		}
	</style>`).appendTo(document.head);
}
