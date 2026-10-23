// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

// Deferred Expense Settings: the expense accounts to choose from (ledgers), the prepaid ones (asset ledgers); both
// shown without the company's suffix
frappe.ui.form.on("Deferred Expense Settings", {
	setup(frm) {
		frm.set_query("expense_account", "accounts", () => ({ filters: { is_group: 0, root_type: "Expense" } }));
		frm.set_query("prepaid_account", "accounts", () => ({ filters: { is_group: 0, root_type: "Asset" } }));
		// the accounts in the grid without the company's suffix (whole on hover): each on one line
		for (const fieldname of ["expense_account", "prepaid_account"]) {
			const df = frappe.meta.get_docfield("Deferred Expense Account", fieldname, frm.doc.name);
			if (df)
				df.formatter = (value) =>
					value
						? `<span title="${frappe.utils.escape_html(value)}">${frappe.utils.escape_html(String(value).replace(/ - [^-]+$/, ""))}</span>`
						: "";
		}
	},
	refresh(frm) {
		window.auto_trust?.align_label_column?.(frm);
	},
});
