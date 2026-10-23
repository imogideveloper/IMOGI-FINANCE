// ERPNext's Bank Statement Import list (its indicator kept): each import by its statement's period (from - to, one
// day once), lines and totals in and out (whole rupiah), the file by its name (as uploaded, not the table it was read
// into)
const imf_bsi_settings = (frappe.listview_settings["Bank Statement Import"] = frappe.listview_settings["Bank Statement Import"] || {});
imf_bsi_settings.add_fields = [...new Set([...(imf_bsi_settings.add_fields || []), "statement_from"])];
// its columns in this order whatever the fields' order (auto_trust's list_view_columns.js; its CSS by these places)
imf_bsi_settings.column_order = ["statement_to", "bank_account", "statement_lines", "statement_credit", "statement_debit", "import_file"];
imf_bsi_settings.formatters = Object.assign(imf_bsi_settings.formatters || {}, {
	import_file: (value) => {
		const name = value ? decodeURIComponent(String(value).split("/").pop()).replace(/-read(\.csv)$/i, "$1") : "";
		return `<span title="${frappe.utils.escape_html(value || "")}">${frappe.utils.escape_html(name)}</span>`;
	},
	statement_to: (value, df, doc) => {
		if (!value) return "<span></span>";
		const to = frappe.datetime.str_to_user(value);
		const from = doc.statement_from && doc.statement_from !== value ? `${frappe.datetime.str_to_user(doc.statement_from)} – ` : "";
		return `<span>${from}${to}</span>`;
	},
	statement_lines: (value) => `<span>${cint(value) || ""}</span>`,
	statement_credit: (value) => imf_bsi_list_amount(value),
	statement_debit: (value) => imf_bsi_list_amount(value),
});

function imf_bsi_list_amount(value) {
	return flt(value) ? `<span>${format_currency(Math.round(flt(value)), frappe.boot.sysdefaults.currency, 0)}</span>` : "<span></span>";
}

// its Group By (auto_trust's list_group_by.js): by year, month and day of the statement's period, status, account
imf_bsi_settings.group_by_levels = {
	fields: ["statement_to", "status", "bank_account"],
};
