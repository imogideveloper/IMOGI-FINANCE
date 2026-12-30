// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

// Accrual Register list (as the Imogi Transport site's, with the branch; user 2026-12-30): each service by its name, whose it
// is, its month and what is left of it; a month's accruals from Excel
frappe.listview_settings["Accrual Register"] = {
	add_fields: ["status", "docstatus"],
	after_subject: ["service_name", "branch"],
	onload(listview) {
		if (frappe.model.can_create("Accrual Register")) listview.page.add_inner_button(__("Upload Excel"), () => imf_accrual_upload(listview));
	},
	formatters: {
		// (without the company's letters behind it: "Electricity - AIO")
		accrual_type: (value) => `<span title="${frappe.utils.escape_html(value || "")}">${frappe.utils.escape_html(String(value || "").replace(/ - [^-]+$/, ""))}</span>`,
		// (nothing left: a dash, so what is still open stands out)
		outstanding_accrual: (value) => (flt(value) ? `<span>${format_currency(value, null, 0)}</span>` : '<span class="text-muted">—</span>'),
		service_period: (value) => (value ? `<span>${moment(value).format("MMM YYYY")}</span>` : ""),
	},
	get_indicator(doc) {
		const colour = { Draft: "gray", Open: "orange", "Partially Settled": "blue", Cleared: "green", Released: "purple", Closed: "green", Cancelled: "red" };
		return [__(doc.status), colour[doc.status] || "gray", `status,=,${doc.status}`];
	},
};

// one file a month: a template with what was accrued before (or every branch), filled in and sent back as drafts
function imf_accrual_upload(listview) {
	const last = moment().endOf("month");
	const dialog = new frappe.ui.Dialog({
		title: __("Upload Accruals"),
		size: "large",
		fields: [
			{ fieldtype: "Section Break", label: __("1. Download the Template") },
			{
				fieldname: "start_from",
				fieldtype: "Select",
				label: __("Start From"),
				reqd: 1,
				default: "Previous Accruals",
				options: [
					{ value: "Previous Accruals", label: __("Previous Accruals") },
					{ value: "All Branches", label: __("All Branches") },
					{ value: "Empty", label: __("Empty") },
				],
				description: __("Previous Accruals: layanan yang pernah di-accrual dan belum ada di bulan ini. All Branches: satu baris per cabang per jenis."),
			},
			{ fieldname: "company", fieldtype: "Link", options: "Company", label: __("Company"), reqd: 1, default: frappe.defaults.get_user_default("Company") },
			{ fieldtype: "Column Break" },
			{ fieldname: "service_month", fieldtype: "Date", label: __("Service Month"), reqd: 1, default: last.format("YYYY-MM-DD"), description: __("Tanggal berapa saja di bulan pemakaiannya") },
			{ fieldname: "posting_date", fieldtype: "Date", label: __("Posting Date"), reqd: 1, default: last.format("YYYY-MM-DD"), description: __("Tanggal estimasi masuk pembukuan, biasanya akhir bulan") },
			{ fieldtype: "Section Break" },
			{ fieldname: "download", fieldtype: "Button", label: __("Download Template"), click: () => download() },
			{ fieldtype: "Section Break", label: __("2. Upload the Filled File") },
			{ fieldname: "file", fieldtype: "HTML", options: `<input type="file" accept=".xlsx" aria-label="${__("Upload the Filled File")}"><p class="text-muted small" style="margin: 8px 0 0">${__("Baris tanpa Amount dilewati. Semua masuk sebagai Draft, belum dijurnal.")}</p>` },
		],
		primary_action_label: __("Create Drafts"),
		primary_action: ({ company }) => send(company),
	});
	const download = () => {
		const values = dialog.get_values();
		if (!values) return;
		const { company, start_from, service_month, posting_date } = values;
		open_url_post("/api/method/imogi_finance.accrual_upload.template", { company, start_from, service_month, posting_date });
	};
	const send = async (company) => {
		const file = dialog.fields_dict.file.$wrapper.find("input")[0].files[0];
		if (!file) return frappe.show_alert({ message: __("Choose the filled file first."), indicator: "orange" });
		const content = await new Promise((resolve, reject) => {
			const reader = Object.assign(new FileReader(), { onload: () => resolve(reader.result), onerror: reject });
			reader.readAsDataURL(file);
		});
		dialog.disable_primary_action();
		try {
			const made = await frappe.xcall("imogi_finance.accrual_upload.create_drafts", { company, content }, "POST", { freeze: true });
			dialog.hide();
			frappe.show_alert({ message: __("{0} draft accruals made. Check them, then select and Submit.", [made.length]), indicator: "green" }, 7);
			listview.refresh();
		} finally {
			dialog.enable_primary_action();
		}
	};
	dialog.show();
}
