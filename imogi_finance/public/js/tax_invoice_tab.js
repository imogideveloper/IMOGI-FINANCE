// The Tax Invoice (Faktur Pajak) of Expense Request, purchase request (Request for Quotation), Purchase Invoice and
// Sales Invoice (their Tax Invoice tab /
// section, see imogi_finance.tax_invoice_check): the tax invoice's DPP, PPN and NPWP beside the document's,
// entered in the Tax Invoice column or read from the attached PDF (imogi_finance.tax_invoice_ocr), each row
// marked and the result (Matched / Mismatch, as the server sets tax_invoice_status) on top. Loaded for each of
// them by doctype_js (as it is, no build).
(() => {
	// document -> its own figures (as tax_invoice_check.DOCUMENTS), the column title, and whether its tax
	// invoice can still be changed once submitted (an invoice's often comes later)
	const DOCUMENTS = {
		"Expense Request": { dpp: "total", ppn: "total_ppn", npwp: "supplier_tax_id", column: __("Request"), after_submit: false, direction: "Input", party: __("supplier"), chosen_on_details: true },
		"Purchase Invoice": { dpp: "base_net_total", ppn: "ppn_amount", npwp: "tax_id", column: __("Invoice"), after_submit: true, direction: "Input", party: __("supplier"), chosen_on_details: true },
		"Sales Invoice": { dpp: "base_net_total", ppn: "base_total_taxes_and_charges", npwp: "tax_id", column: __("Invoice"), after_submit: true, direction: "Output", party: __("customer") },
		// the purchase request (Auto Trust's used-car RFQ): chosen in its Taxes and Charges, its PPN worked out
		// with its taxes (request_for_quotation.js)
		"Request for Quotation": { dpp: "total", ppn: "ppn_amount", npwp: "vendor_tax_id", column: __("Request"), after_submit: true, direction: "Input", party: __("vendor"), chosen_on_details: true },
	};
	// one script for them all (each loads it): handlers registered once, for all of them
	for (const dt of Object.keys(DOCUMENTS)) {
		if (frappe._imf_tax_invoice_tab?.[dt]) continue;
		(frappe._imf_tax_invoice_tab ||= {})[dt] = true;
		const config = DOCUMENTS[dt];
		frappe.ui.form.on(dt, {
			setup(frm) {
				// the party's uploaded tax invoices not used yet (see tax_invoice_check.tax_invoice_query)
				frm.set_query("tax_invoice", () => ({
					query: "imogi_finance.tax_invoice_check.tax_invoice_query",
					filters: {
						direction: config.direction,
						company: frm.doc.company,
						npwp: frm.doc[config.npwp],
						reference_doctype: frm.doctype,
						reference_name: frm.doc.name,
					},
				}));
			},
			refresh(frm) {
				render(frm, config);
				listen(frm, config);
				describe_party(frm, config);
			},
			// a tax invoice chosen: its figures at once (the server takes them again on save)
			async tax_invoice(frm) {
				const values = frm.doc.tax_invoice
					? (await frappe.db.get_value("Tax Invoice OCR Upload", frm.doc.tax_invoice, ["fp_no", "fp_date", "npwp", "dpp", "ppn", "harga_jual", "potongan_harga", "uang_muka", "tax_invoice_file"])).message || {}
					: {};
				frm._imf_from_pick = true;  // its file is read already: not again (see tax_invoice_file)
				await frm.set_value({
					tax_invoice_no: values.fp_no || null,
					tax_invoice_date: values.fp_date || null,
					fp_npwp: values.npwp || null,
					fp_dpp: values.dpp || 0,
					fp_harga_jual: flt(values.harga_jual) ? flt(values.harga_jual) - flt(values.potongan_harga) - flt(values.uang_muka) : values.dpp || 0,
					fp_ppn: values.ppn || 0,
					...(values.tax_invoice_file ? { tax_invoice_file: values.tax_invoice_file } : {}),
				});
				frm._imf_from_pick = false;
				render(frm, config);
			},
			[config.npwp]: (frm) => {
				update(frm, config);
				describe_party(frm, config);
			},
			async tax_invoice_file(frm) {
				if (frm._imf_from_pick || frm._reading_tax_invoice) return;
				if (frm.doc.tax_invoice_file && editable(frm, config) && (await ocr_enabled())) read(frm, config);
			},
			fp_dpp: (frm) => update(frm, config),
			fp_harga_jual: (frm) => update(frm, config),
			ppn_rounding: (frm) => update(frm, config),
			fp_ppn: (frm) => update(frm, config),
			fp_npwp: (frm) => update(frm, config),
			[config.dpp]: (frm) => update(frm, config),
			[config.ppn]: (frm) => update(frm, config),
			// an invoice's totals are set by its own calculation (no field events): updated when shown
			validate: (frm) => update(frm, config),
		});
	}

	// Harga Jual: the transaction's value on the tax invoice (less Potongan / Uang Muka), against the document's
	// total; its DPP is less with DPP Nilai Lain (code 04: 11/12 of it), shown under it then
	const ROWS = [
		{ label: "Harga Jual", own: "dpp", invoice: "fp_harga_jual", fallback: "fp_dpp", amount: true },
		// only for DPP Nilai Lain (the DPP below the Harga Jual): 11/12 of the document's value
		{ label: "DPP Nilai Lain", own: "dpp", invoice: "fp_dpp", amount: true, nilai_lain: true },
		{ label: "PPN", own: "ppn", invoice: "fp_ppn", amount: true },
		// only with a rounding (an Expense Request's PPN Rounding): the rate's PPN plus it is the tax invoice's
		// (any difference, unless Max PPN Rounding is set)
		{ label: "PPN Rounding", rounding: true, amount: true },
	];

	function row_key(row) {
		return row.nilai_lain ? "nilai_lain" : row.rounding ? "rounding" : row.invoice;
	}

	function editable(frm, config) {
		return frm.doc.docstatus === 0 || (config.after_submit && frm.doc.docstatus === 1);
	}

	function render(frm, config) {
		const field = frm.fields_dict.tax_invoice_check;
		if (!field) return;
		add_styles();
		const can_edit = editable(frm, config);
		const $wrapper = field.$wrapper.empty().append(`
			<div class="imf-fp">
				<div class="imf-fp-head">
					<span class="imf-fp-title">${__("Check Against the {0}", [config.column])}</span>
					<span class="imf-fp-actions">
						<button type="button" class="btn btn-xs btn-default imf-fp-read hide">${__("Read with OCR")}</button>
						<span class="imf-fp-status"></span>
					</span>
				</div>
				${config.chosen_on_details ? `<div class="imf-fp-chosen"></div>` : ""}
				<table class="imf-fp-table">
					<thead><tr><th></th><th>${config.column}</th><th>${__("Tax Invoice")}</th><th></th></tr></thead>
					<tbody></tbody>
				</table>
			</div>`);
		$wrapper.find(".imf-fp-read").on("click", () => read(frm, config));
		// chosen on the Details tab: a click there
		$wrapper.on("click", ".imf-fp-choose", (e) => {
			e.preventDefault();
			frm.scroll_to_field("tax_invoice");
		});
		ocr_enabled().then((on) =>
			$wrapper.find(".imf-fp-read").toggleClass("hide", !(on && can_edit && frm.doc.tax_invoice_file))
		);
		const $body = $wrapper.find("tbody");
		for (const row of ROWS) {
			const $row = $(`<tr data-row="${row_key(row)}" class="${row.amount ? "imf-fp-amount" : ""}">
				<th>${__(row.label)}</th><td class="imf-fp-request"></td><td class="imf-fp-invoice"></td><td class="imf-fp-mark"></td>
			</tr>`).appendTo($body);
			$row.find(".imf-fp-invoice").addClass("imf-fp-static");
		}
		update(frm, config);
		// the tab shown: the invoice's totals may have changed meanwhile
		if (!frm._imf_tab_listener) {
			frm._imf_tab_listener = true;
			$(frm.wrapper).on("shown.bs.tab click", ".form-tabs .nav-link", () => setTimeout(() => update(frm, config), 50));
		}
	}

	// a party without NPWP: every uploaded tax invoice is offered, said under the field
	function describe_party(frm, config) {
		if (!frm.fields_dict.tax_invoice) return;
		// none under the field when chosen on the Details tab (an Expense Request's): the dropdown says it (below)
		const description = config.chosen_on_details
			? ""
			: !frm.doc[config.npwp]
			? __("The {0} has no NPWP: every uploaded tax invoice is offered. Set the {0}'s Tax ID to narrow them.", [config.party])
			: __("The {0}'s tax invoices uploaded (Tax Invoice OCR Upload), not used yet; or attach its PDF below", [config.party]);
		frm.set_df_property("tax_invoice", "description", description);
		// the dropdown: a plain word on what it shows (not Frappe's "Filtered by" of the query's filters), and no
		// "Create a new" (a tax invoice is uploaded, its PDF read)
		frm.set_df_property("tax_invoice", "only_select", 1);
		frm.set_df_property(
			"tax_invoice",
			"filter_description",
			frm.doc[config.npwp]
				? __("Tax invoices of NPWP {0}, not used yet", [frappe.utils.escape_html(frm.doc[config.npwp])])
				: __("The {0} has no NPWP: all tax invoices not used yet", [config.party])
		);
	}

	function update(frm, config) {
		const $wrapper = frm.fields_dict.tax_invoice_check?.$wrapper;
		if (!$wrapper?.find(".imf-fp").length) return;
		const digits = (value) => (value || "").replace(/\D/g, "");
		// an NPWP in both forms: the 16-digit one of a company is the 15-digit one with a 0 in front
		const npwp_key = (value) => {
			const number = digits(value);
			return number.length === 16 && number.startsWith("0") ? number.slice(1) : number;
		};
		const results = [];
		for (const row of ROWS) {
			const $row = $wrapper.find(`tr[data-row="${row_key(row)}"]`);
			if (row.rounding) {
				const rounding = flt(frm.doc.ppn_rounding);
				$row.toggle(!!rounding);
				if (rounding) {
					$row.find(".imf-fp-request").html((rounding > 0 ? "+" : "") + format_currency(rounding, frappe.boot.sysdefaults.currency));
					$row.find(".imf-fp-static").html("");
					$row.find(".imf-fp-mark").html("").attr("title", "");
				}
				continue;
			}
			const nilai_lain = flt(frm.doc.fp_dpp) && flt(frm.doc.fp_harga_jual) && Math.abs(flt(frm.doc.fp_dpp) - flt(frm.doc.fp_harga_jual)) > 1;
			if (row.nilai_lain) $row.toggle(!!nilai_lain);
			if (row.nilai_lain && !nilai_lain) continue;
			// rounded to the rupiah, as the tax invoice's DPP
			const own = row.nilai_lain ? Math.round(flt(frm.doc[config[row.own]]) * 11 / 12) : frm.doc[config[row.own]];
			const invoice = frm.doc[row.invoice] || (row.fallback && frm.doc[row.fallback]);
			// (an Expense Request's in whole rupiah, as its form shows its amounts)
			const whole = frm.doctype === "Expense Request";
			const show = (value) =>
				row.amount
					? format_currency(whole ? Math.round(flt(value)) : value || 0, frappe.boot.sysdefaults.currency, whole ? 0 : undefined)
					: frappe.utils.escape_html(value || "-");
			$row.find(".imf-fp-request").html(show(own));
			$row.find(".imf-fp-static").html(invoice ? show(invoice) : "-");
			if (row.nilai_lain) $row.find(".imf-fp-request").attr("title", __("11/12 × {0}", [show(frm.doc[config[row.own]])]));
			let ok = null;
			if (row.amount ? flt(invoice) : digits(invoice)) {
				// the PPN with its rounding (shown on the row under it)
				const expected = row.own === "ppn" ? flt(own) + flt(frm.doc.ppn_rounding) : flt(own);
				ok = row.amount ? Math.abs(flt(invoice) - expected) <= 1 : npwp_key(invoice) === npwp_key(own);
				results.push(ok);
			}
			$row.toggleClass("imf-fp-bad", ok === false);
			$row.find(".imf-fp-mark")
				.html(ok === null ? "" : frappe.utils.icon(ok ? "check" : "x", "sm"))
				.attr("title", ok === false && row.amount ? __("Difference: {0}", [format_currency(flt(invoice) - flt(own))]) : "");
		}
		// the number chosen on the Details tab (a link to its upload), or a way there
		if (config.chosen_on_details) {
			const no = frm.doc.tax_invoice_no || frm.doc.tax_invoice;
			$wrapper.find(".imf-fp-chosen").html(
				frm.doc.tax_invoice
					? `<span class="imf-fp-chosen-label">${__("Tax Invoice No")}</span>
						<a href="/desk/tax-invoice-ocr-upload/${encodeURIComponent(frm.doc.tax_invoice)}">${frappe.utils.escape_html(no)}</a>
						${frm.doc.tax_invoice_date ? `<span class="text-muted">· ${frappe.datetime.str_to_user(frm.doc.tax_invoice_date)}</span>` : ""}
						${editable(frm, config) ? `<a href="#" class="imf-fp-choose imf-fp-change">${__("Change")}</a>` : ""}`
					: `<span class="imf-fp-chosen-label">${__("Tax Invoice No")}</span>
						<span class="text-muted">${__("Not chosen yet")}</span>
						${editable(frm, config) ? `<a href="#" class="imf-fp-choose imf-fp-change">${__("Choose on the Details tab")}</a>` : ""}`
			);
		}
		if (frm._reading_tax_invoice) {
			$wrapper.find(".imf-fp-status").html(`<span class="indicator-pill blue">${__("Reading the tax invoice…")}</span>`);
			render_badge(frm, config, $wrapper);
			return;
		}
		const [label, color] = !results.length
			? [__("Enter the tax invoice's figures"), "gray"]
			: results.every(Boolean)
			? [__("Matches the {0}", [config.column.toLowerCase()]), "green"]
			: [__("Differs from the {0}", [config.column.toLowerCase()]), "orange"];
		$wrapper.find(".imf-fp-status").html(`<span class="indicator-pill ${color}">${label}</span>`);
		render_badge(frm, config, $wrapper);
	}

	// the same on the Details tab (an Expense Request's tax_invoice_badge, under the PPh; a purchase request's,
	// under its Tax Invoice No): Read with OCR and the
	// status, so the user needs not go to the Tax Invoice tab; nothing until a tax invoice is chosen or attached
	function render_badge(frm, config, $card) {
		const field = frm.fields_dict.tax_invoice_badge;
		if (!field) return;
		const has_invoice = frm.doc.tax_invoice || frm.doc.tax_invoice_file;
		const $badge = field.$wrapper.empty();
		if (!has_invoice) return;
		const $row = $(`<div class="imf-fp-mini"></div>`).appendTo($badge);
		const $read = $(`<button type="button" class="btn btn-xs btn-default hide">${__("Read with OCR")}</button>`)
			.appendTo($row)
			.on("click", () => read(frm, config));
		ocr_enabled().then((on) => {
			$read.toggleClass("hide", !(on && editable(frm, config) && frm.doc.tax_invoice_file && !frm._reading_tax_invoice));
			place_badge(frm, $badge, $row);
		});
		$row.append($card.find(".imf-fp-status").html());
		place_badge(frm, $badge, $row);
	}

	// under the Tax Invoice No itself (a purchase request's, in a narrow column): where its input starts, or
	// further left when the button and status would not fit there (never cut); elsewhere (an Expense Request's,
	// under the PPh) the shared label column of the CSS
	function place_badge(frm, $badge, $row) {
		const input = frm.fields_dict.tax_invoice?.$wrapper?.find(".control-input")[0];
		const column = $badge.closest(".form-column")[0];
		if (!input || !column || input.closest(".form-column") !== column) return;
		requestAnimationFrame(() => {
			const box = $badge[0].getBoundingClientRect();
			if (!box.width) return;
			const children = [...$row[0].children].filter((child) => child.offsetParent);
			const needed = children.reduce((sum, child) => sum + child.getBoundingClientRect().width, 0) + 8 * Math.max(children.length - 1, 0);
			const offset = input.getBoundingClientRect().left - box.left;
			$row.css("padding-left", `${Math.max(0, Math.min(offset, box.width - needed))}px`);
		});
	}

	// Reading the PDF: its Tax Invoice record is made / updated and read in the background; the result comes
	// back by realtime and fills the tab, for the user to save (Update, on a submitted invoice).
	let ocr_enabled_cache;
	function ocr_enabled() {
		ocr_enabled_cache ||= frappe.xcall("imogi_finance.tax_invoice_ocr.ocr_enabled");
		return ocr_enabled_cache;
	}

	async function read(frm, config) {
		if (frm.is_new() || frm.is_dirty()) await frm.save(frm.doc.docstatus === 1 ? "Update" : undefined);
		frm._reading_tax_invoice = true;
		update(frm, config);
		try {
			const name = await frappe.xcall("imogi_finance.tax_invoice_ocr.read_for", {
				doctype: frm.doctype,
				name: frm.doc.name,
				file_url: frm.doc.tax_invoice_file,
				company: frm.doc.company,
			});
			if (frm.doc.tax_invoice !== name) frm.set_value("tax_invoice", name);
			// realtime may not reach this browser: ask until read
			let tries = 0;
			clearInterval(frm._imf_poll);
			frm._imf_poll = setInterval(async () => {
				if (!frm._reading_tax_invoice || ++tries > 80) return clearInterval(frm._imf_poll);
				const data = await frappe.xcall("imogi_finance.tax_invoice_ocr.reading", { name });
				if (data && !["Queued", "Processing"].includes(data.ocr_status)) {
					clearInterval(frm._imf_poll);
					take_result(frm, config, data);
				}
			}, 1500);
		} catch (e) {
			frm._reading_tax_invoice = false;
			update(frm, config);
		}
	}

	function listen(frm, config) {
		if (frm._imf_read_listener) return;
		frm._imf_read_listener = true;
		frappe.realtime.on("imogi_tax_invoice_read", (data) => {
			if (cur_frm !== frm || data.reference_doctype !== frm.doctype || data.reference_name !== frm.doc.name) return;
			take_result(frm, config, data);
		});
	}

	function take_result(frm, config, data) {
		{
			if (!frm._reading_tax_invoice) return;
			frm._reading_tax_invoice = false;
			if (data.ocr_status !== "Done") {
				update(frm, config);
				frappe.msgprint({ title: __("Tax Invoice Not Read"), message: data.ocr_error || __("Reading failed."), indicator: "red" });
				return;
			}
			const chosen = frm.doc.tax_invoice === data.tax_invoice ? frm.script_manager.trigger("tax_invoice") : frm.set_value("tax_invoice", data.tax_invoice);
			Promise.resolve(chosen).then(() => {
				frappe.show_alert({ message: __("Tax invoice read: check the figures and save."), indicator: "green" });
			});
		}
	}

	function add_styles() {
		if (document.getElementById("imf-fp-styles")) return;
		$(`<style id="imf-fp-styles">
			.imf-fp { border: 1px solid var(--border-color); border-radius: var(--border-radius-md); padding: 10px 12px; }
			.imf-fp-head { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; margin-bottom: 8px; gap: 8px; }
			.imf-fp-actions { display: flex; align-items: center; gap: 8px; margin-left: auto; }
			.imf-fp-title, .imf-fp-actions > *, .imf-fp-actions .indicator-pill { white-space: nowrap; }
			.imf-fp-title { font-weight: 600; color: var(--heading-color); font-size: var(--text-md); }
			.imf-fp-chosen { display: flex; align-items: baseline; gap: 8px; margin-bottom: 8px; white-space: nowrap; font-size: var(--text-base); }
			.imf-fp-chosen-label { color: var(--text-muted); font-weight: 500; }
			.imf-fp-chosen a:not(.imf-fp-change) { font-weight: 600; }
			.imf-fp-change { margin-left: auto; font-size: var(--text-sm); }
			/* under the PPh, where its input starts (the form's shared label column) */
			.imf-fp-mini { display: flex; align-items: center; gap: 8px; white-space: nowrap; padding-left: calc(var(--at-label-width, 0px) + 12px); margin-top: -4px; }
			.imf-fp-table { width: 100%; border-collapse: collapse; font-size: var(--text-base); }
			.imf-fp-table th, .imf-fp-table td { padding: 4px 8px; vertical-align: middle; }
			.imf-fp-table thead th { color: var(--text-muted); font-weight: 500; font-size: var(--text-sm); border-bottom: 1px solid var(--border-color); }
			.imf-fp-table thead th:nth-child(2) { text-align: right; }
			.imf-fp-table tbody th { color: var(--text-muted); font-weight: 500; width: 1%; white-space: nowrap; }
			.imf-fp-table tbody tr + tr > * { border-top: 1px solid var(--border-color); }
			.imf-fp-request, .imf-fp-static { white-space: nowrap; }
			.imf-fp-note { font-size: var(--text-xs); color: var(--text-muted); }
			.imf-fp-invoice { width: 45%; }
			.imf-fp-invoice .form-group, .imf-fp-invoice .frappe-control { margin: 0; display: block !important; }
			.imf-fp-invoice .control-input-wrapper, .imf-fp-invoice .control-input, .imf-fp-invoice input { width: 100%; max-width: none !important; }
			.imf-fp-amount .imf-fp-request, .imf-fp-amount .imf-fp-static, .imf-fp-amount input { text-align: right; }
			.imf-fp-table td.imf-fp-mark { width: 28px; text-align: center; color: var(--green-600); }
			.imf-fp-bad td.imf-fp-mark, .imf-fp-bad .imf-fp-request { color: var(--red-600); }
			/* a column with nothing shown in it (an Expense Request's Tax Invoice tab: its fields are in Details): left
			   out, the check across the tab instead of squeezed to its right half */
			.form-section:has(.frappe-control[data-fieldname="tax_invoice_check"]) > .section-body > .form-column:not(:has(.frappe-control:not(.hide-control))) { display: none; }
			.form-section:has(.frappe-control[data-fieldname="tax_invoice_check"]) > .section-body > .form-column:not(:has(~ .form-column, + .form-column)),
			.form-section:has(.frappe-control[data-fieldname="tax_invoice_check"]) > .section-body:not(:has(> .form-column:first-child .frappe-control:not(.hide-control))) > .form-column:has(.frappe-control[data-fieldname="tax_invoice_check"]) {
				flex: 1 1 100%; max-width: 760px;
			}
		</style>`).appendTo(document.head);
	}
})();
