// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

// Customer Receipt (kuitansi tagihan): its rows the customer's submitted invoices (or orders) with something still to
// pay, each filled in when chosen (its date, what it is for, what is left; all of it to collect); issued (submitted),
// Create Payment Entry for what is paid (a draft Payment Entry over its invoices, imogi_finance/customer_receipt.py)
// and, with an e-materai, Record E-materai (its serial number, its cost booked).
frappe.ui.form.on("Customer Receipt", {
	setup(frm) {
		frm.set_query("reference_name", "items", () => {
			const filters = { docstatus: 1, customer: frm.doc.customer, company: frm.doc.company };
			if (frm.doc.bill_for === "Sales Invoice") filters.outstanding_amount = [">", 0];
			else Object.assign(filters, { per_billed: ["<", 100], status: ["!=", "Closed"] });
			return { filters };
		});
		frm.set_query("customer", () => ({ filters: { disabled: 0 } }));
	},
	refresh(frm) {
		window.auto_trust?.align_label_column?.(frm);
		if (frm.doc.docstatus === 1 && ["Issued", "Partially Paid"].includes(frm.doc.status)) {
			frm.add_custom_button(__("Create Payment Entry"), () => imf_receipt_payment_dialog(frm)).addClass("btn-primary");
		}
		if (frm.doc.docstatus === 1 && frm.doc.stamp_type === "E-materai" && !frm.doc.stamp_journal_entry) {
			frm.add_custom_button(__("Record E-materai"), () => imf_receipt_stamp_dialog(frm));
		}
		if (frm.doc.docstatus === 1 && (frm.doc.payments || []).length) {
			frm.add_custom_button(__("Payment Entries"), () => frappe.set_route("List", "Payment Entry", { customer_receipt: frm.doc.name }), __("View"));
		}
	},
	customer(frm) {
		frm.clear_table("items");
		frm.refresh_field("items");
	},
	bill_for(frm) {
		frm.clear_table("items");
		frm.refresh_field("items");
	},
});

frappe.ui.form.on("Customer Receipt Item", {
	items_add(frm, cdt, cdn) {
		frappe.model.set_value(cdt, cdn, "reference_doctype", frm.doc.bill_for);
	},
	reference_name(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.reference_name) return;
		frappe
			.xcall("imogi_finance.customer_receipt.reference_details", { doctype: frm.doc.bill_for, name: row.reference_name })
			.then((details) => {
				Object.entries(details).forEach(([field, value]) => frappe.model.set_value(cdt, cdn, field, value));
				imf_receipt_total(frm);
			});
	},
	amount(frm) {
		imf_receipt_total(frm);
	},
	items_remove(frm) {
		imf_receipt_total(frm);
	},
});

function imf_receipt_total(frm) {
	frm.set_value("total_amount", (frm.doc.items || []).reduce((sum, row) => sum + flt(row.amount), 0));
}

// what is paid: its amount (all that is left, by default), how, into which account (the mode's for the company), when
// and its reference; a draft Payment Entry made and opened, to be checked and submitted
function imf_receipt_payment_dialog(frm) {
	const dialog = new frappe.ui.Dialog({
		title: __("Payment for {0}", [frm.doc.name]),
		fields: [
			{ fieldname: "amount", fieldtype: "Currency", label: __("Amount Paid"), reqd: 1, default: frm.doc.outstanding_amount, options: "Company:company:default_currency" },
			{ fieldname: "mode_of_payment", fieldtype: "Link", label: __("Paid By"), options: "Mode of Payment", reqd: 1 },
			{ fieldname: "paid_to", fieldtype: "Link", label: __("Into Account"), options: "Account", reqd: 1,
				get_query: () => ({ filters: { company: frm.doc.company, is_group: 0, account_type: ["in", ["Bank", "Cash"]] } }) },
			{ fieldname: "column", fieldtype: "Column Break" },
			{ fieldname: "posting_date", fieldtype: "Date", label: __("Date"), reqd: 1, default: frappe.datetime.get_today() },
			{ fieldname: "reference_no", fieldtype: "Data", label: __("Reference No.") },
			{ fieldname: "reference_date", fieldtype: "Date", label: __("Reference Date"), default: frappe.datetime.get_today() },
		],
		primary_action_label: __("Create Payment Entry"),
		primary_action(values) {
			frappe
				.xcall("imogi_finance.customer_receipt.make_payment_entry", { receipt: frm.doc.name, ...values })
				.then((name) => {
					dialog.hide();
					frappe.set_route("Form", "Payment Entry", name);
				});
		},
	});
	// (the mode's account for the company)
	dialog.fields_dict.mode_of_payment.df.onchange = () => {
		const mode = dialog.get_value("mode_of_payment");
		if (!mode) return;
		frappe.db
			.get_value("Mode of Payment Account", { parent: mode, company: frm.doc.company }, "default_account")
			.then(({ message }) => message?.default_account && dialog.set_value("paid_to", message.default_account));
	};
	dialog.show();
}

// an e-materai: its serial number, date and image; its cost booked (the settings' accounts)
function imf_receipt_stamp_dialog(frm) {
	const dialog = new frappe.ui.Dialog({
		title: __("E-materai for {0}", [frm.doc.name]),
		fields: [
			{ fieldname: "serial", fieldtype: "Data", label: __("Serial No."), reqd: 1 },
			{ fieldname: "stamp_date", fieldtype: "Date", label: __("Date"), reqd: 1, default: frappe.datetime.get_today() },
			{ fieldname: "image", fieldtype: "Attach Image", label: __("E-materai Image") },
		],
		primary_action_label: __("Record"),
		primary_action(values) {
			frappe.xcall("imogi_finance.customer_receipt.record_e_materai", { receipt: frm.doc.name, ...values }).then((journal) => {
				dialog.hide();
				frappe.show_alert({ message: __("E-materai recorded, its cost booked in {0}", [journal]), indicator: "green" });
				frm.reload_doc();
			});
		},
	});
	dialog.show();
}
