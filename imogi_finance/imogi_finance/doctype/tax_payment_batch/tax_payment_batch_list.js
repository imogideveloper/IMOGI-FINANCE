// Tax Payment Batch list: the tax by its name (PPN, PPh 23, PPh 4(2): its payable account's), the tax month with
// its year, the amount in whole rupiah; its status, overdue in orange (a draft past its due date), paid late in
// yellow
frappe.listview_settings["Tax Payment Batch"] = {
	add_fields: ["status", "pph_account", "year", "due_date", "payment_date", "docstatus"],
	has_indicator_for_draft: 1,
	get_indicator(doc) {
		if (doc.status === "Cancelled" || doc.docstatus === 2) return [__("Cancelled"), "red", "status,=,Cancelled"];
		if (doc.status === "Paid" || doc.docstatus === 1) {
			return doc.due_date && doc.payment_date > doc.due_date
				? [__("Paid Late"), "yellow", "status,=,Paid"]
				: [__("Paid"), "green", "status,=,Paid"];
		}
		return doc.due_date && doc.due_date < frappe.datetime.get_today()
			? [__("Overdue"), "orange", "status,=,Draft"]
			: [__("Draft"), "gray", "status,=,Draft"];
	},
	formatters: {
		// (as HTML: Frappe reads a formatter's plain text as a selector)
		tax_type: (value, df, doc) => `<span>${frappe.utils.escape_html(imf_txp_tax_name(value, doc.pph_account))}</span>`,
		month: (value, df, doc) => `<span>${__(value)} ${doc.year || ""}</span>`,
		amount: (value) => format_currency(Math.round(flt(value)), frappe.boot.sysdefaults.currency, 0),
	},
};

// "PPh 23", "PPh 4(2)" from its payable account ("2143.000 - Hutang PPh 23 - AT", "... PPh 4 Ayat 2 ...")
function imf_txp_tax_name(tax_type, account) {
	if (tax_type !== "PPh") return tax_type || "";
	const match = String(account || "").match(/PPh\s*(\d+)(?:\s*(?:Ayat|\()\s*(\d+))?/i);
	return match ? `PPh ${match[1]}${match[2] ? `(${match[2]})` : ""}` : "PPh";
}
