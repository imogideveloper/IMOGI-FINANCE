// Budget Request Reason list: the request kind it is for as plain text, whole (Frappe's pill for a Select cuts
// "Additional Budget Request" / "Budget Reclass Request")
frappe.listview_settings["Budget Request Reason"] = {
	formatters: {
		applies_to: (value) => (value ? `<span>${frappe.utils.escape_html(__(value))}</span>` : ""),
	},
};
