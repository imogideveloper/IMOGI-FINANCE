// ERPNext's Bank Account list (the company's own accounts): its ledger account without the company's suffix, whole
// on hover ("1121.002 - Bank Permata - AT" was cut on a laptop)
(() => {
	const settings = (frappe.listview_settings["Bank Account"] ||= {});
	settings.formatters = Object.assign(settings.formatters || {}, {
		account: (value) =>
			value ? `<span title="${frappe.utils.escape_html(value)}">${frappe.utils.escape_html(String(value).replace(/ - [^-]+$/, ""))}</span>` : "",
	});
})();
