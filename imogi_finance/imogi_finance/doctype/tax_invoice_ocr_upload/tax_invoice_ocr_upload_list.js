// Tax Invoice OCR Upload list: ID (the tax invoice number), Date, Party (with IN / OUT, one line), DPP, PPN, Verification
// Status (or the reading's, while read or when it failed), FP Status (with the document it is used in); newest
// tax invoice first. One
// action, Upload Tax Invoice: one PDF or many, each read in the background.
const IMF_PILLS = {
	verification_status: { "Needs Review": "orange", Verified: "green", Rejected: "gray" },
	fp_status: { Available: "green", Used: "orange" },
};
const imf_pill = (label, color) => `<span class="indicator-pill ${color}">${frappe.utils.escape_html(label)}</span>`;

frappe.listview_settings["Tax Invoice OCR Upload"] = {
	add_fields: ["ocr_status", "direction", "fp_no", "reference_name"],
	column_order: ["fp_date", "party_name", "dpp", "ppn", "verification_status", "fp_status"],
	formatters: {
		// the reading comes first: a row still read or that failed says so
		verification_status(value, df, doc) {
			if (["Queued", "Processing"].includes(doc.ocr_status)) return imf_pill(__("Reading…"), "blue");
			if (doc.ocr_status === "Failed") return imf_pill(__("Read Failed"), "red");
			return value ? imf_pill(__(value), IMF_PILLS.verification_status[value] || "gray") : "";
		},
		fp_status(value, df, doc) {
			if (!value) return "";
			// used: the document using it (orange says used; the full word on hover)
			const label = value === "Used" && doc.reference_name ? doc.reference_name : __(value);
			return `<span title="${frappe.utils.escape_html(value === "Used" && doc.reference_name ? `${__("Used")}: ${doc.reference_name}` : __(value))}">${imf_pill(label, IMF_PILLS.fp_status[value] || "gray")}</span>`;
		},
		party_name(value, df, doc) {
			const out = doc.direction === "Output";
			return `<span class="imf-party"><span class="imf-direction imf-direction-${out ? "out" : "in"}">${out ? __("OUT") : __("IN")}</span>${frappe.utils.escape_html(value || "")}</span>`;
		},
	},
	// the list's Add (and Ctrl+B): the upload dialog, labelled so (see refresh)
	primary_action() {
		upload(cur_list);
	},
	refresh(listview) {
		const $btn = listview.page.btn_primary;
		const label = __("Upload Tax Invoice");
		if (!$btn?.length || $btn.attr("data-label") === label) return;
		$btn.attr({ "data-label": label, title: label });
		$btn.find(".hidden-xs").html(`<span>${label}</span>`);
		$btn.find("use").attr("href", "#icon-upload");
	},
	onload(listview) {
		add_styles();
		// the list follows the reading: realtime, else asked while a row is being read
		frappe.realtime.on("imogi_tax_invoice_read", () => listview.refresh());
		clearInterval(listview._imf_poll);
		listview._imf_poll = setInterval(() => {
			const reading = (listview.data || []).some((d) => ["Queued", "Processing"].includes(d.ocr_status));
			if (reading && frappe.get_route_str() === listview.page_name) listview.refresh();
		}, 3000);
	},
};

function upload(listview) {
	frappe.prompt(
		[
			{ fieldname: "direction", fieldtype: "Select", label: __("Type"), options: "Input\nOutput", default: "Input", reqd: 1,
				description: __("Input: suppliers' (Faktur Masukan); Output: ours (Faktur Keluaran)") },
			{ fieldname: "company", fieldtype: "Link", label: __("Company"), options: "Company", reqd: 1,
				default: frappe.defaults.get_user_default("Company") },
		],
		({ direction, company }) => {
			let added = 0;
			new frappe.ui.FileUploader({
				allow_multiple: true,
				restrictions: { allowed_file_types: [".pdf"] },
				dialog_title: __("Upload Tax Invoice"),
				on_success(file) {
					frappe
						.xcall("imogi_finance.tax_invoice_ocr.upload", { file_url: file.file_url, direction, company })
						.then(() => {
							added += 1;
							frappe.show_alert({ message: __("{0} tax invoice(s) added, reading…", [added]), indicator: "blue" });
							listview.refresh();
						});
				},
			});
		},
		__("Upload Tax Invoice"),
		__("Choose Files")
	);
}

function add_styles() {
	if (document.getElementById("imf-list-styles")) return;
	$(`<style id="imf-list-styles">
		.imf-direction { display: inline-block; font-size: 10px; font-weight: 600; line-height: 16px; padding: 0 5px;
			border-radius: 4px; margin-right: 6px; vertical-align: 1px; }
		.imf-direction-in { background: var(--blue-50); color: var(--blue-600); }
		.imf-direction-out { background: var(--purple-50, var(--gray-100)); color: var(--purple-600, var(--gray-700)); }
		.imf-party { white-space: nowrap; }
	</style>`).appendTo(document.head);
}
