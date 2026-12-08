// Purchase Invoice: only what an expense bill needs, made from an Expense Request or not (its lines are expenses
// either way: the Items grid has no item). The fields of buying stock (price list, barcode, stock update, landed
// cost, shipping), of other kinds of invoice (paid at once, return, internal, subscription) and the duplicates
// (company-currency totals, rounding) are hidden; a paid-at-once, return or stock one keeps its own checkbox
// shown. Loaded by doctype_js, no build.
(() => {
	if (frappe._imf_purchase_invoice) return;
	frappe._imf_purchase_invoice = true;

	const EXPENSE_HIDDEN = [
		// header
		"naming_series", "posting_time", "set_posting_time", "is_paid", "is_return",
		// each line has its cost center (the request's lines', see the Items table)
		"cost_center",
		// set from the request's PPh (its Tax Withholding Entry shows it)
		"apply_tds",
		// items
		"currency_and_price_list", "scan_barcode", "update_stock", "is_subcontracted", "total_qty", "claimed_landed_cost_amount",
		// taxes and totals
		"tax_category", "shipping_rule", "incoterm",
		"base_taxes_and_charges_added", "base_taxes_and_charges_deducted", "base_total_taxes_and_charges",
		// the same four lines the Expense Request shows -- Total (DPP), PPN, PPh, Grand Total. What is dropped here
		// says nothing the four do not: "Taxes and Charges Added" is the PPN again, "Total Taxes and Charges" is the
		// PPN less the PPh, and an advance that is nil is not news (it comes back the moment there is one).
		"taxes_and_charges_added", "total_taxes_and_charges", "total_advance",
		"use_company_roundoff_cost_center", "disable_rounded_total", "rounding_adjustment", "rounded_total",
		"section_break_44", "write_off",
		// address & contact, terms
		"company_shipping_address_section", "terms_section_break",
		// more info
		"subscription_section", "printing_settings", "is_internal_supplier", "sender", "title",
	];

	const KEPT_WHEN_SET = ["is_paid", "is_return", "update_stock", "total_advance"];

	frappe.ui.form.on("Purchase Invoice", {
		setup(frm) {
			// the amounts in whole rupiah and the Items grid's account by its name (whole on hover), as the Expense
			// Request's
			imf_whole_rupiah("Purchase Invoice", "Purchase Invoice Item");
			const account = frappe.meta.get_docfield("Purchase Invoice Item", "expense_account", frm.doc.name);
			if (account)
				account.formatter = (value) =>
					value
						? `<span title="${frappe.utils.escape_html(value)}">${frappe.utils.escape_html(String(value).replace(/ - [^-]+$/, "").replace(/^[\d.]+ - /, ""))}</span>`
						: "";
			// the Items grid's cost center without the company's suffix, as the Expense Request's
			const cost_center = frappe.meta.get_docfield("Purchase Invoice Item", "cost_center", frm.doc.name);
			if (cost_center)
				cost_center.formatter = (value) => (value ? frappe.utils.escape_html(String(value).replace(/ - [^-]+$/, "")) : "");
		},
		onload(frm) {
			live_ppn(frm);
			keep_labels(frm);
		},
		refresh(frm) {
			hide_extras(frm);
			label_taxes(frm);
		},
		taxes_and_charges: label_taxes,
		posting_date: label_taxes,
		// PPh on every line (an invoice not made from an Expense Request; the server does it again on save)
		pph_category(frm) {
			label_taxes(frm);
			if (frm.doc.expense_request) return;
			// (the preview is drawn by label_taxes, once the rate and the account are known)
			const category = frm.doc.pph_category || null;
			frm.doc.apply_tds = category ? 1 : 0;
			for (const row of frm.doc.items || []) {
				row.apply_tds = category ? 1 : 0;
				row.tax_withholding_category = category;
			}
			frm.refresh_field("items");
		},
	});

	// the totals as the Expense Request's, labelled with their rates: Total (DPP), PPN 11%, PPh 23 2%, Grand Total
	// (after ERPNext's own labels, which add the currency)
	async function label_taxes(frm) {
		const rates = frm.doc.taxes_and_charges || frm.doc.pph_category
			? await frappe.xcall("imogi_finance.imogi_finance.doctype.expense_request.expense_request.get_tax_rates", {
					ppn_template: frm.doc.taxes_and_charges || null,
					tax_withholding_category: frm.doc.pph_category || null,
					date: frm.doc.posting_date,
					company: frm.doc.company || null,
					expense_request: frm.doc.expense_request || null,
			  })
			: {};
		frm._imf_pph = {
			rate: rates.pph_rate || 0,
			account: rates.pph_account || null,
			round_off: rates.pph_round_off || 0,
			request: rates.request_pph || null,
		};
		if (sync_pph(frm)) frm.cscript?.calculate_taxes_and_totals?.();
		const rate = (value) => `${format_number(value, null, value % 1 ? 2 : 0)}%`;
		const pph_name = (frm.doc.pph_category || "").split(" - ")[0] || __("PPh");
		const labels = {
			total: __("Total (DPP)"),
			ppn_amount: rates.ppn_rate ? `${__("PPN")} ${rate(rates.ppn_rate)}` : __("PPN"),
			taxes_and_charges_deducted: frm.doc.pph_category && rates.pph_rate ? `${pph_name} ${rate(rates.pph_rate)}` : __("PPh"),
			ppn_rounding: __("PPN Rounding"),
			grand_total: __("Grand Total"),
			outstanding_amount: __("Outstanding"),
		};
		frm._imf_labels = labels;
		setTimeout(() => apply_labels(frm), 0);
	}

	function apply_labels(frm) {
		for (const [fieldname, label] of Object.entries(frm._imf_labels || {})) {
			if (frm.fields_dict[fieldname]?.df.label !== label) frm.set_df_property(fieldname, "label", label);
		}
		// the items' Amount without the currency, as the Expense Request's
		const amount = frm.fields_dict.items?.grid?.docfields?.find((df) => df.fieldname === "amount");
		if (amount && amount.label !== __("Amount")) frm.fields_dict.items.grid.update_docfield_property("amount", "label", __("Amount"));
	}

	// ERPNext labels the totals again (with the currency) whenever it refreshes them: ours put back after it
	function keep_labels(frm) {
		const cscript = frm.cscript;
		if (!cscript?.set_dynamic_labels || cscript._imf_keep_labels) return;
		cscript._imf_keep_labels = true;
		const set_dynamic_labels = cscript.set_dynamic_labels;
		cscript.set_dynamic_labels = function (...args) {
			const result = set_dynamic_labels.apply(this, args);
			apply_labels(frm);
			return result;
		};
	}

	// the PPN at the rate follows the taxes as ERPNext calculates them (the server sets it again on save)
	function live_ppn(frm) {
		const cscript = frm.cscript;
		if (!cscript?.calculate_taxes_and_totals || cscript._imf_live_ppn) return;
		cscript._imf_live_ppn = true;
		const calculate = cscript.calculate_taxes_and_totals;
		cscript.calculate_taxes_and_totals = function (...args) {
			const result = calculate.apply(this, args);
			frm.doc.ppn_amount = flt(frm.doc.taxes_and_charges_added) - flt(frm.doc.ppn_rounding);
			frm.refresh_field("ppn_amount");
			// the PPh row follows the lines: a rate typed, a line added, a line removed
			if (!this._imf_pph_busy && sync_pph(frm)) {
				this._imf_pph_busy = true;
				try {
					calculate.apply(this, args);
					frm.doc.ppn_amount = flt(frm.doc.taxes_and_charges_added) - flt(frm.doc.ppn_rounding);
					frm.refresh_field("ppn_amount");
				} finally {
					this._imf_pph_busy = false;
				}
			}
			return result;
		};
	}

	// The PPh shown while the invoice is still being written.
	//
	// ERPNext withholds on the server, inside validate, and has no browser-side preview of it at all --
	// its own form script only empties the withholding table. So until Save the row does not exist: the
	// totals say "PPh 0" and the Grand Total is too high by the whole withholding, which reads as a
	// broken calculation rather than as a figure that has not been worked out yet.
	//
	// The row is therefore drawn here with the arithmetic the server will use (base_net_amount of the
	// lines that withhold, at the category's rate, rounded to whole rupiah when the category says so),
	// and the server remains the authority: `update_tax_rows` finds this row by
	// `is_tax_withholding_account` and overwrites its amount on save, so nothing is counted twice, and
	// `_remove_zero_tax_rows` drops it if it comes to nothing. An invoice made from an Expense Request
	// shows that request's own PPh, because that is what the server writes onto it (set_pph_base).
	//
	// Returns whether anything changed, so the caller recalculates once and then stops.
	function sync_pph(frm) {
		if (frm.doc.docstatus !== 0) return false;
		const info = frm._imf_pph || {};
		const rows = frm.doc.taxes || [];
		let row = rows.find((entry) => entry.is_tax_withholding_account);

		const base = (frm.doc.items || []).reduce(
			(sum, line) => sum + (line.apply_tds ? flt(line.base_net_amount ?? line.net_amount ?? line.amount) : 0),
			0
		);
		// A rate in force **on this invoice's date** is the whole condition. An Expense Request keeps the rate it
		// was made with, so it goes on showing a PPh even for an invoice dated before the rate begins -- and the
		// server, which looks the rate up by the invoice's own date, withholds nothing there. Showing the request's
		// figure anyway is how an invoice came to carry a PPh with no ledger entry behind it and refuse to submit.
		const request = frm.doc.expense_request && info.rate ? info.request : null;
		const raw = request ? flt(request.amount) : (base * flt(info.rate)) / 100;
		const amount =
			frm.doc.pph_category && info.account && info.rate
				? info.round_off
					? Math.round(raw)
					: flt(raw, 2)
				: 0;

		if (!amount) {
			if (!row) return false;
			frm.doc.taxes = rows.filter((entry) => entry !== row);
			frm.refresh_field("taxes");
			return true;
		}

		if (row && row.account_head === info.account && flt(row.tax_amount) === amount && row.add_deduct_tax === "Deduct") {
			return false;
		}
		if (!row) {
			row = frm.add_child("taxes", { is_tax_withholding_account: 1, category: "Total" });
		}
		Object.assign(row, {
			charge_type: "Actual",
			add_deduct_tax: "Deduct",
			account_head: info.account,
			description: info.account,
			cost_center: row.cost_center || frm.doc.cost_center || "",
			tax_amount: amount,
			// an Actual row the client engine must not work out again from a rate
			dont_recompute_tax: 1,
		});
		frm.refresh_field("taxes");
		return true;
	}

	// only hidden (never shown back: some are hidden for other reasons too); again after ERPNext's own refresh,
	// which shows the Series of a new invoice (erpnext.toggle_naming_series)
	function hide_extras(frm) {
		// the Series too, which ERPNext shows again on a new invoice
		window.auto_trust?.force_display?.(frm, { naming_series: false });
		// (a paid-at-once, return or stock invoice says so)
		const kept = KEPT_WHEN_SET.filter((fieldname) => frm.doc[fieldname]);
		const fields = EXPENSE_HIDDEN.filter((fieldname) => frm.fields_dict[fieldname] && !kept.includes(fieldname));
		// a draft owes nothing yet -- its Outstanding is only its Grand Total said twice
		if (frm.doc.docstatus === 0 && frm.fields_dict.outstanding_amount) fields.push("outstanding_amount");
		const hide = () => frm.toggle_display(fields, false);
		hide();
		setTimeout(hide, 0);
	}
})();
