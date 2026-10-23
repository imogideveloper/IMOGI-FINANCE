// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

frappe.ui.form.on("Tax Invoice OCR Upload", {
	refresh(frm) {
		listen(frm);
		if (frm.is_new() || !frm.doc.tax_invoice_file) return;
		const busy = ["Queued", "Processing"].includes(frm.doc.ocr_status);
		frm.add_custom_button(frm.doc.ocr_status === "Done" ? __("Read Again") : __("Read Tax Invoice"), () =>
			frappe
				.call("imogi_finance.tax_invoice_ocr.read_tax_invoice", { name: frm.doc.name })
				.then(() => frm.reload_doc())
		).prop("disabled", busy);
		frm.dashboard.clear_headline();
		if (busy) {
			frm.dashboard.set_headline(__("Reading the tax invoice…"), "blue");
			wait_for_reading(frm);
		} else if (frm.doc.ocr_status === "Failed") {
			frm.dashboard.set_headline(frappe.utils.escape_html(frm.doc.ocr_error || __("Reading failed")), "red");
		}
		if (frm.doc.ocr_status === "Done" && frm.doc.verification_status === "Needs Review") {
			frm.add_custom_button(__("Mark Verified"), () => frm.set_value("verification_status", "Verified").then(() => frm.save()));
		}
	},
	// a typed number: the upload is named after it
	after_save(frm) {
		if (frm.doc.fp_no && frm.doc.fp_no !== frm.doc.name) {
			frappe
				.xcall("imogi_finance.imogi_finance.doctype.tax_invoice_ocr_upload.tax_invoice_ocr_upload.rename_after_save", {
					name: frm.doc.name,
				})
				.then((name) => name !== frm.doc.name && frappe.set_route("Form", frm.doctype, name));
		}
	},
});

// the background reading done: the form follows (and its new name, the tax invoice number), told by realtime or,
// where realtime does not reach, by asking every 1.5 s while it waits
function listen(frm) {
	if (frm._imf_listener) return;
	frm._imf_listener = true;
	frappe.realtime.on("imogi_tax_invoice_read", (data) => follow(frm, data));
}

function follow(frm, data) {
	if (!data || cur_frm !== frm || ![data.tax_invoice, data.previous_name].includes(frm.doc.name)) return;
	if (["Queued", "Processing"].includes(data.ocr_status)) return;
	clearInterval(frm._imf_poll);
	frm._imf_poll = null;
	if (data.tax_invoice !== frm.doc.name) frappe.set_route("Form", frm.doctype, data.tax_invoice);
	else frm.reload_doc();
}

function wait_for_reading(frm) {
	if (frm._imf_poll) return;
	const name = frm.doc.name;
	let tries = 0;
	frm._imf_poll = setInterval(() => {
		if (cur_frm !== frm || frm.doc.name !== name || ++tries > 80) {
			clearInterval(frm._imf_poll);
			frm._imf_poll = null;
			return;
		}
		frappe.xcall("imogi_finance.tax_invoice_ocr.reading", { name }).then((data) => follow(frm, data));
	}, 1500);
}
