// Reset Data Testing — floating button, Administrator only, on every desk page (bottom-right).
// Triggers imogi_finance.reset_testing.reset_transactions, which deletes all transaction data of
// every company (and their ledger results) while keeping master/setup data. UAT helper.

(function () {
	function isAdmin() {
		return frappe.session && frappe.session.user === "Administrator";
	}

	function injectButton() {
		if (!isAdmin()) return;
		if (document.getElementById("imogi-reset-testing-btn")) return;
		if (!document.body) return;

		const btn = document.createElement("button");
		btn.id = "imogi-reset-testing-btn";
		btn.type = "button";
		btn.innerHTML = '<span style="margin-right:6px">\u{1F9EA}</span>Reset Data Testing';
		Object.assign(btn.style, {
			position: "fixed",
			right: "20px",
			bottom: "20px",
			zIndex: "1030",
			background: "#c0392b",
			color: "#fff",
			border: "none",
			borderRadius: "22px",
			padding: "10px 16px",
			fontSize: "13px",
			fontWeight: "600",
			boxShadow: "0 2px 10px rgba(0,0,0,.25)",
			cursor: "pointer",
		});
		btn.addEventListener("mouseenter", function () { btn.style.background = "#a93226"; });
		btn.addEventListener("mouseleave", function () { btn.style.background = "#c0392b"; });
		btn.addEventListener("click", openDialog);
		document.body.appendChild(btn);
	}

	function openDialog() {
		const d = new frappe.ui.Dialog({
			title: __("Reset Data Testing"),
			indicator: "red",
			fields: [
				{
					fieldtype: "HTML",
					options:
						'<div style="line-height:1.6">' +
						'<p><b style="color:#c0392b">\u26A0 This permanently deletes ALL transaction data</b> ' +
						"of every company (Sales/Purchase Orders, Invoices, Payments, Stock & Journal entries, " +
						"GL / Stock Ledger entries, Expense Requests, Customer Receipts, Payroll, etc.).</p>" +
						"<p>Master &amp; setup data are kept: Accounts, Cost Centers, Warehouses, Items, " +
						"Customers, Suppliers, Employees, BOM, Approval Settings, Tax Profiles, Budget Plans.</p>" +
						"<p>Type <code>RESET</code> below to confirm.</p></div>",
				},
				{ fieldtype: "Data", fieldname: "confirm", label: __("Type RESET to confirm"), reqd: 1 },
			],
			primary_action_label: __("Delete Test Transactions"),
			primary_action(values) {
				if (((values && values.confirm) || "").trim().toUpperCase() !== "RESET") {
					frappe.msgprint(__("Please type RESET to confirm."));
					return;
				}
				d.hide();
				frappe.dom.freeze(__("Starting reset\u2026"));
				frappe.call({
					method: "imogi_finance.reset_testing.reset_transactions",
					freeze: false,
					callback(r) {
						frappe.dom.unfreeze();
						const recs = (r && r.message && r.message.records) || [];
						frappe.msgprint({
							title: __("Reset started"),
							indicator: "orange",
							message: __(
								"Deletion is running in the background. Tracking record(s): {0}. " +
									"Refresh your lists in a moment to see transactions cleared.",
								[recs.join(", ") || "-"]
							),
						});
					},
					error() {
						frappe.dom.unfreeze();
					},
				});
			},
		});
		d.show();
	}

	$(document).on("app_ready", injectButton);
	$(document).on("page-change", injectButton);
	if (window.frappe && frappe.router && frappe.router.on) {
		frappe.router.on("change", injectButton);
	}
	$(injectButton);
})();
