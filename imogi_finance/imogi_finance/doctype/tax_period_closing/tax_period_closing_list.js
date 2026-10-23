// Tax Period Closing list: the month's result in whole rupiah, closed / draft as their status
frappe.listview_settings["Tax Period Closing"] = {
	formatters: {
		ppn_payable: (value) => format_currency(value, frappe.boot.sysdefaults.currency, 0),
	},
};
