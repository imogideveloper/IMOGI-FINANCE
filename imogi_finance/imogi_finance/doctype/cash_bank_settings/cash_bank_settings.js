// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

// Cash Bank Settings: the cash / bank accounts to choose from (ledgers)
frappe.ui.form.on("Cash Bank Settings", {
	setup(frm) {
		frm.set_query("account", "signers", () => ({ filters: { is_group: 0, account_type: ["in", ["Bank", "Cash"]] } }));
	},
	refresh(frm) {
		window.auto_trust?.align_label_column?.(frm);
	},
});
