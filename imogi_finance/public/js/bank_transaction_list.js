// ERPNext's Bank Transaction list (its indicator kept), as a statement reads: the ID without its "ACC-", who (a line
// with no one, as a cash deposit or the bank's fee, by what it is), in green and out red in whole rupiah (a nil side
// blank), a month's lines on one page (100)
const imf_bt_settings = (frappe.listview_settings["Bank Transaction"] = frappe.listview_settings["Bank Transaction"] || {});
imf_bt_settings.add_fields = [...new Set([...(imf_bt_settings.add_fields || []), "description"])];

// (the list's first column: its ID, or its title field, Bank Account, showing the ID)
const imf_bt_id = (value, df, doc) => String(doc.name || "").replace(/^ACC-/, "");
imf_bt_settings.formatters = Object.assign(imf_bt_settings.formatters || {}, {
	name: imf_bt_id,
	bank_account: imf_bt_id,
	bank_party_name: (value, df, doc) =>
		value
			? `<span>${frappe.utils.escape_html(value)}</span>`
			: `<span class="text-muted">${frappe.utils.escape_html(imf_bt_kind(doc.description))}</span>`,
	deposit: (value) => imf_bt_amount(value, "var(--green-600, #16a34a)"),
	withdrawal: (value) => imf_bt_amount(value, "var(--red-600, #dc2626)"),
});

const imf_bt_onload = imf_bt_settings.onload;
imf_bt_settings.onload = function (listview) {
	imf_bt_onload && imf_bt_onload(listview);
	listview.page_length = listview.selected_page_count = 100;
	// (its label on the form, "Name on Statement", is long for a column header: a line's party, or what it is)
	imf_bt_party_header(listview);
	if (!imf_bt_settings._imf_header) {
		imf_bt_settings._imf_header = true;
		const refresh = imf_bt_settings.refresh;
		imf_bt_settings.refresh = (view) => {
			refresh && refresh(view);
			imf_bt_party_header(view);
		};
	}
	listview.$paging_area?.find(".btn-paging").removeClass("btn-info").filter("[data-value='100']").addClass("btn-info");
};

// what a line with no one on it is, by the bank's description
const IMF_BT_KINDS = [
	[/^SETORAN TUNAI/, "Cash deposit"],
	[/^TARIK(AN)? TUNAI/, "Cash withdrawal"],
	[/^BIAYA TXN/, "Transfer fee"],
	[/^BIAYA ADM/, "Bank admin fee"],
	[/^BUNGA/, "Interest"],
	[/^PAJAK BUNGA/, "Interest tax"],
	[/^MPN/, "Tax payment"],
];

function imf_bt_kind(description) {
	const text = String(description || "").trim().toUpperCase();
	const kind = IMF_BT_KINDS.find(([pattern]) => pattern.test(text));
	return kind ? __(kind[1]) : "";
}

function imf_bt_amount(value, color) {
	return flt(value)
		? `<span style="color: ${color}">${format_currency(Math.round(flt(value)), frappe.boot.sysdefaults.currency, 0)}</span>`
		: "<span></span>";
}

function imf_bt_party_header(listview) {
	listview.$result?.find(".list-row-head [data-sort-by='bank_party_name']").text(__("Party"));
}

// its Group By (auto_trust's list_group_by.js): by year, month and day of its date, status, account
imf_bt_settings.group_by_levels = {
	fields: ["date", "status", "bank_account"],
};
