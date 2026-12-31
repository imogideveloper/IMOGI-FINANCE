// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

// CG Clearing: the money of a CG Register given its owner. The register chosen gives what is left of it; the customer, the invoices
// it most likely pays; the rest is added up as it is typed.
const IMF_CGC = "imogi_finance.cg_clearing.";
const IMF_CGS = "imogi_finance.cg_special.";
const IMF_CGC_INVOICE = "Invoice";
const IMF_CGC_SPECIAL = ["Other Receipt", "Internal Transfer", "Refund"];
const IMF_CGC_GIVEN = ["target_account", "cost_center", "existing_transfer", "transfer_out", "paid_from", "recipient_name", "recipient_bank", "recipient_account_no", "reason", "evidence"];

frappe.ui.form.on("CG Clearing", {
	setup(frm) {
		frm.set_query("cg_register", () => ({ query: `${IMF_CGC}register_query` }));
		frm.set_query("customer", () => ({ query: `${IMF_CGC}customer_query`, filters: { company: frm.doc.company } }));
		frm.set_query("customer_receipt", () => ({ query: `${IMF_CGC}receipt_query`, filters: { customer: frm.doc.customer, company: frm.doc.company } }));
		frm.set_query("sales_order", () => ({ query: `${IMF_CGC}order_query`, filters: { customer: frm.doc.customer, company: frm.doc.company } }));
		frm.set_query("sales_invoice", "invoices", () => ({
			query: `${IMF_CGC}invoice_query`,
			filters: {
				company: frm.doc.company,
				customer: frm.doc.customer,
				customer_receipt: frm.doc.customer_receipt,
				taken: (frm.doc.invoices || []).map((row) => row.sales_invoice).filter(Boolean),
			},
		}));
		frm.set_query("account", "deductions", () => ({
			filters: { company: frm.doc.company, is_group: 0, disabled: 0, account_type: ["not in", ["Receivable", "Payable", "Bank", "Cash"]] },
		}));
		frm.set_query("cost_center", () => ({ filters: { company: frm.doc.company, is_group: 0 } }));
		frm.set_query("cost_center", "deductions", () => ({ filters: { company: frm.doc.company, is_group: 0 } }));
		frm.set_query("target_account", () => ({ query: `${IMF_CGS}target_query`, filters: { company: frm.doc.company } }));
		frm.set_query("existing_transfer", () => ({ query: `${IMF_CGS}transfer_query`, filters: { cg_register: frm.doc.cg_register } }));
		frm.set_query("transfer_out", () => ({ query: `${IMF_CGS}withdrawal_query`, filters: { cg_register: frm.doc.cg_register } }));
		frm.set_query("paid_from", () => ({ filters: { company: frm.doc.company, is_group: 0, disabled: 0, account_type: "Bank" } }));
		imf_whole_rupiah("CG Clearing", "CG Clearing Invoice", "CG Clearing Deduction");
	},
	onload(frm) {
		for (const fieldname of ["level_1_approved_on", "level_2_approved_on", "level_3_approved_on", "rejected_on"]) {
			const df = frm.fields_dict[fieldname]?.df;
			if (df) Object.assign(df, { hide_timezone: 1, description: "" });
		}
		// the invoice or transfer clicked on the register (Possible Match): for that register, type and customer only
		const clicked = frappe.imf_cg_clicked;
		frappe.imf_cg_clicked = null;
		frm._imf_chosen = frm.is_new() && clicked?.cg_register === frm.doc.cg_register ? clicked : null;
		if (!frm.is_new()) return;
		if (frm.doc.amended_from) {
			Object.assign(frm.doc, { status: "Draft", payment_entry: null, payment_voucher: null, journal_entry: null, reversal_journal: null, reversal_date: null, reversal_reason: null, duplicate_of: null, proceed_reason: null, posting_date: frappe.datetime.get_today() });
			return imf_cgc_register(frm);
		}
		// (new from a register's button: chosen already, not filled yet)
		if (frm.doc.cg_register && !frm.doc.company) frm.trigger("cg_register");
	},
	refresh(frm) {
		// (its register follows it, approved or posted elsewhere too: not shown as it was)
		if (frm.doc.docstatus) frappe.model.clear_doc("CG Register", frm.doc.cg_register);
		// (cancelled with it, not before it: Frappe's "cancel all linked documents")
		frm.ignore_doctypes_on_cancel_all = ["Payment Entry", "CG Register", "Journal Entry", "Administrative Payment Voucher", "Bank Transaction"];
		const given = ["sender_name", "bank_description", "payment_entry", "payment_voucher", "journal_entry", "cg_account", "receivable_account", "branch", "company"];
		imogi_finance.keep_empty_fields(frm, given);
		for (const fieldname of given) frm.refresh_field(fieldname);
		frm._imf_deducted = flt(frm.doc.deduction_total);
		const colour = { "Pending Approval": "orange", Approved: "blue", "Waiting for Payment": "orange", Posted: "green", Rejected: "red", Reversed: "gray", Cancelled: "red" };
		if (frm.doc.docstatus) frm.page.set_indicator(__(frm.doc.status), colour[frm.doc.status] || "gray");
		if (["Other Receipt", "Internal Transfer"].includes(frm.doc.clearing_type)) {
			imf_approval_steps(frm);
			imf_cgc_approval(frm);
		}
		// (approved and paid there)
		if (frm.doc.docstatus === 1 && frm.doc.status === "Waiting for Payment") {
			frm.page.set_primary_action(__("Payment Voucher"), () => frappe.set_route("Form", "Administrative Payment Voucher", frm.doc.payment_voucher));
		}
		if (frm.doc.__onload?.closed) imf_cg_reverse(frm);
		// (the payment that may be the same money: told here, not only its number)
		const $same = frm.fields_dict.duplicate_of.$wrapper;
		$same.find(".imf-same").remove();
		const same = frm.doc.duplicate_of && frm.doc.__onload?.same_payment;
		if (same) $("<div class='imf-same small text-muted'></div>").text(same).appendTo($same.find(".control-input-wrapper"));
		const detached = flt(frm.doc.__onload?.detached);
		if (frm.doc.docstatus === 1 && detached) {
			frm.set_intro(__("{0} dari clearing ini sudah dilepas dari invoicenya dan sekarang jadi uang muka customer.", [format_currency(detached, frm.doc.currency, 0)]), "orange");
		}
		const voucher = frm.doc.payment_entry || frm.doc.journal_entry;
		if (frm.doc.docstatus && voucher) {
			frm.add_custom_button(__("General Ledger"), () =>
				frappe.set_route("query-report", "General Ledger", {
					company: frm.doc.company,
					voucher_no: voucher,
					from_date: frm.doc.posting_date,
					to_date: frm.doc.posting_date,
				})
			);
		}
	},
	async cg_register(frm) {
		if (await imf_cgc_register(frm)) await imf_cgc_fill(frm);
	},
	clearing_type: (frm) => imf_cgc_fill(frm),
	// (one or the other)
	existing_transfer: (frm) => frm.doc.existing_transfer && frm.doc.transfer_out && frm.set_value("transfer_out", null),
	transfer_out: (frm) => frm.doc.transfer_out && frm.doc.existing_transfer && frm.set_value("existing_transfer", null),
	customer(frm) {
		Object.assign(frm.doc, { customer_receipt: null, sales_order: null, has_receipt: 0 });
		frm.refresh_fields();
		return imf_cgc_fill(frm);
	},
	customer_receipt: (frm) => imf_cgc_fill(frm),
	clearing_amount(frm) {
		if (frm.doc.clearing_type !== IMF_CGC_INVOICE) imf_cgc_total(frm);
	},
});

frappe.ui.form.on("CG Clearing Invoice", {
	async sales_invoice(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		const chosen = row.sales_invoice;
		if (!chosen) return;
		const values = await frappe.xcall(`${IMF_CGC}invoice_details`, { sales_invoice: chosen });
		if (row.sales_invoice !== chosen) return;
		Object.assign(row, values, { allocated_amount: 0 });
		// (what the money still covers)
		const left = flt(frm.doc.available_amount) + imf_cgc_sum(frm.doc.deductions, "amount") - imf_cgc_sum(frm.doc.invoices, "allocated_amount");
		row.allocated_amount = Math.max(Math.min(flt(row.outstanding_amount), left), 0);
		imf_cgc_total(frm);
	},
	allocated_amount: (frm) => imf_cgc_total(frm),
	invoices_remove: (frm) => imf_cgc_total(frm),
});

frappe.ui.form.on("CG Clearing Deduction", {
	amount: (frm) => imf_cgc_deducted(frm),
	deductions_remove: (frm) => imf_cgc_deducted(frm),
});

const imf_cgc_sum = (rows, field) => flt((rows || []).reduce((total, row) => total + flt(row[field]), 0), 2);

// the register's company, sender and what is left of it; true when it is still the one chosen
async function imf_cgc_register(frm) {
	const chosen = frm.doc.cg_register;
	const values = chosen ? await frappe.xcall(`${IMF_CGC}describe`, { cg_register: chosen }) : { available_amount: 0, sender_name: null, bank_description: null };
	if (frm.doc.cg_register !== chosen) return false;
	Object.assign(frm.doc, values);
	imf_cgc_total(frm);
	frm.refresh_fields();
	return true;
}

// the customer's receipt and the invoices the money most likely pays; an advance: all of what is left
async function imf_cgc_fill(frm) {
	if (frm.doc.docstatus) return;
	const { cg_register, customer, clearing_type, customer_receipt } = frm.doc;
	const clicked = frm._imf_chosen;
	const same = clicked && clicked.cg_register === cg_register && clicked.clearing_type === clearing_type && (clicked.customer || null) === (customer || null);
	const chosen = same ? clicked.name : null;
	const asked = (frm._imf_cgc_asked = (frm._imf_cgc_asked || 0) + 1);
	if (IMF_CGC_SPECIAL.includes(clearing_type)) {
		const values = cg_register ? await frappe.xcall(`${IMF_CGS}values_for`, { cg_register, clearing_type, chosen }) : { clearing_amount: 0 };
		if (asked !== frm._imf_cgc_asked) return;
		for (const fieldname of IMF_CGC_GIVEN) frm.doc[fieldname] = null;
		Object.assign(frm.doc, { customer: null, customer_receipt: null, sales_order: null, has_receipt: 0 }, values);
		frm.clear_table("invoices");
		frm.clear_table("deductions");
		imf_cgc_total(frm);
		frm.refresh_fields();
		return frm.dirty();
	}
	const found = cg_register && customer ? await frappe.xcall(`${IMF_CGC}customer_values`, { cg_register, customer, customer_receipt, chosen }) : { invoices: [] };
	if (asked !== frm._imf_cgc_asked) return;
	Object.assign(frm.doc, { has_receipt: found.has_receipt || 0, customer_receipt: found.customer_receipt || null, clearing_amount: 0 });
	for (const fieldname of IMF_CGC_GIVEN) frm.doc[fieldname] = null;
	frm.clear_table("invoices");
	frm.clear_table("deductions");
	if (clearing_type === IMF_CGC_INVOICE) {
		for (const values of found.invoices) frm.add_child("invoices", values);
		Object.assign(frm.doc, { sales_order: null, branch: found.branch || null });
	} else {
		frm.doc.branch = found.register_branch || null;
		frm.doc.clearing_amount = flt(frm.doc.available_amount);
	}
	frm._imf_deducted = 0;
	imf_cgc_total(frm);
	frm.refresh_fields();
	frm.dirty();
}

// what the customer kept or the bank took is paid on the invoice too: the allocation follows it, within what is left to pay and what
// the money covers
function imf_cgc_deducted(frm) {
	const deducted = imf_cgc_sum(frm.doc.deductions, "amount");
	let more = deducted - flt(frm._imf_deducted);
	frm._imf_deducted = deducted;
	const rows = frm.doc.invoices || [];
	const spare = flt(frm.doc.available_amount) + deducted - imf_cgc_sum(rows, "allocated_amount");
	more = more > 0 ? Math.min(more, Math.max(spare, 0)) : Math.min(spare, 0);
	for (const row of more > 0 ? rows : [...rows].reverse()) {
		if (!more) break;
		const step = more > 0 ? Math.min(more, flt(row.outstanding_amount) - flt(row.allocated_amount)) : -Math.min(-more, flt(row.allocated_amount));
		row.allocated_amount = flt(flt(row.allocated_amount) + step, 2);
		more = flt(more - step, 2);
	}
	imf_cgc_total(frm);
}

function imf_cgc_total(frm) {
	const doc = frm.doc;
	for (const row of doc.invoices || []) row.remaining_amount = flt(flt(row.outstanding_amount) - flt(row.allocated_amount), 2);
	if (doc.clearing_type === IMF_CGC_INVOICE) {
		doc.allocated_total = imf_cgc_sum(doc.invoices, "allocated_amount");
		doc.deduction_total = imf_cgc_sum(doc.deductions, "amount");
		doc.clearing_amount = flt(doc.allocated_total - doc.deduction_total, 2);
	} else {
		doc.allocated_total = doc.deduction_total = 0;
	}
	doc.remaining_amount = flt(flt(doc.available_amount) - flt(doc.clearing_amount), 2);
	for (const fieldname of ["invoices", "deductions", "allocated_total", "deduction_total", "clearing_amount", "remaining_amount"]) frm.refresh_field(fieldname);
}

// whose turn it is: Approve, or Reject with the reason
function imf_cgc_approval(frm) {
	if (frm.doc.docstatus !== 1 || frm.doc.status !== "Pending Approval") return;
	if (frm.doc[`level_${frm.doc.current_level}_user`] !== frappe.session.user) return;
	const done = () => frm.reload_doc();
	frm.page.set_primary_action(__("Approve"), () =>
		frappe.confirm(__("Approve {0} of {1}?", [__(frm.doc.clearing_type), format_currency(frm.doc.clearing_amount, frm.doc.currency, 0)]), () => frm.call("approve").then(done))
	);
	frm.add_custom_button(__("Reject"), () =>
		frappe.prompt(
			{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 },
			({ reason }) => frm.call("reject", { reason }).then(done),
			__("Reject {0}", [frm.doc.name]),
			__("Reject")
		)
	);
}
