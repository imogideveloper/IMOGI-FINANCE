// The accruals an Expense Request / Purchase Invoice / Payment Voucher settles (loaded by doctype_js for each), in a table of
// their own under Items (user 2026-12-30: no popup, filled in by itself). Once a line has its account and cost center, the server
// looks for the accruals open on them (accrual.suggest): one, and it is all filled in; several, and one is chosen from the list;
// none, and it is a plain expense. The table shows and sets the item lines' own fields; the server matches it all again on save
// and submit: what is shown here decides nothing. Special cases (an accrual released, a line on the accrued account itself): the
// Accrual section of the item line's own form.
(() => {
	const DOCTYPES = {
		"Expense Request": "Expense Request Item",
		"Purchase Invoice": "Purchase Invoice Item",
		"Administrative Payment Voucher": "Administrative Payment Voucher Item",
	};
	// what each document's line bills, without its taxes (accrual.ACTUAL)
	const ACTUAL = { "Expense Request": "net_amount", "Purchase Invoice": "base_net_amount", "Administrative Payment Voucher": "amount" };
	let keeping = null; // the line whose account its accrual type is setting
	const FIELDS = [
		"is_accrual", "accrual_type", "service_reference", "service_period", "realization", "accrual_matching", "accrual_note",
		"accrual_register", "accrual_matched_by", "accrual_outstanding", "accrual_amount", "accrual_variance",
	];

	for (const [doctype, child] of Object.entries(DOCTYPES)) {
		if (frappe._imf_accrual?.[doctype]) continue;
		(frappe._imf_accrual ||= {})[doctype] = true;

		frappe.ui.form.on(doctype, {
			setup(frm) {
				frm.set_query("accrual_type", "items", () => ({ filters: { company: frm.doc.company, enabled: 1 } }));
				frm.set_query("accrual_register", "items", (doc, cdt, cdn) => {
					const row = locals[cdt][cdn];
					const filters = { docstatus: 1, company: frm.doc.company, status: ["in", ["Open", "Partially Settled"]] };
					for (const field of ["accrual_type", "cost_center", "service_period", "service_reference"]) if (row[field]) filters[field] = row[field];
					return { filters };
				});
			},
			refresh(frm) {
				draw(frm);
				if (frm.doc.docstatus === 0) ask(frm, frm.is_new(), !frm.is_new());
			},
			// (saved only once the last change was looked up: else a bill could go without its accrual)
			async validate(frm) {
				if (frm._imf_timer) await run(frm);
				else await frm._imf_running;
			},
		});

		const again = (frm, cdt, cdn) => {
			if (cint(locals[cdt]?.[cdn]?.is_accrual) && frm.doc.docstatus === 0) ask(frm);
		};
		// (what the accrual is changed: the one found before is not it any more)
		const identity = (frm, cdt, cdn) => {
			const row = locals[cdt]?.[cdn];
			if (!row || !cint(row.is_accrual)) return;
			row.accrual_register = null;
			again(frm, cdt, cdn);
		};
		// another account or cost center: another bill, looked up anew
		const restart = (frm, cdt, cdn) => {
			const row = locals[cdt]?.[cdn];
			if (!row || frm.doc.docstatus || keeping === cdn) return;
			clear(row);
			row.accrual_skipped = 0;
			ask(frm, true);
		};
		frappe.ui.form.on(child, {
			is_accrual(frm, cdt, cdn) {
				locals[cdt][cdn].accrual_skipped = cint(locals[cdt][cdn].is_accrual) ? 0 : 1;
				ask(frm);
			},
			async accrual_type(frm, cdt, cdn) {
				const row = locals[cdt][cdn];
				if (!row.accrual_type) return identity(frm, cdt, cdn);
				const kind = await frappe.db.get_doc("Accrual Type", row.accrual_type);
				// (its type's expense account; one already on the accrued account stays: it settles it directly)
				const field = doctype === "Administrative Payment Voucher" ? "account" : "expense_account";
				if (![kind.expense_account, kind.accrued_account].includes(row[field])) {
					keeping = cdn;
					await frappe.model.set_value(cdt, cdn, field, kind.expense_account);
					keeping = null;
				}
				row.realization = kind.default_realization || row.realization;
				identity(frm, cdt, cdn);
			},
			service_reference: identity,
			account: restart,
			expense_account: restart,
			cost_center: restart,
			service_period(frm, cdt, cdn) {
				const row = locals[cdt][cdn];
				if (row.service_period) row.service_period = moment(row.service_period).startOf("month").format("YYYY-MM-DD");
				identity(frm, cdt, cdn);
			},
			realization(frm, cdt, cdn) {
				locals[cdt][cdn].accrual_amount = 0;
				again(frm, cdt, cdn);
			},
			accrual_register: again,
			accrual_amount: again,
			amount: again,
			net_amount: again,
			rate: again,
			qty: again,
			discount_amount: again,
			items_remove: (frm) => ask(frm),
		});
	}

	const clear = (row) => {
		for (const field of FIELDS) row[field] = field === "is_accrual" || field.startsWith("accrual_out") || ["accrual_amount", "accrual_variance"].includes(field) ? 0 : null;
	};

	// one question for the whole document, once its changes settle; an answer to an older one is dropped. find_new: the lines not
	// looked at yet too; quiet: only what can be chosen (a document just opened is not changed by it)
	let asked = 0;
	function ask(frm, find_new = false, quiet = false) {
		frm._imf_find = frm._imf_find || find_new;
		frm._imf_quiet = quiet && (frm._imf_quiet ?? true);
		clearTimeout(frm._imf_timer);
		frm._imf_timer = setTimeout(() => run(frm), 350);
	}

	function run(frm) {
		clearTimeout(frm._imf_timer);
		const { _imf_find: find_new, _imf_quiet: quiet } = frm;
		Object.assign(frm, { _imf_timer: null, _imf_find: false, _imf_quiet: undefined });
		const mine = ++asked;
		const wanted = (frm.doc.items || []).some((row) => cint(row.is_accrual) || ((row.expense_account || row.account) && row.cost_center));
		if (!wanted || frm.doc.docstatus) return draw(frm);
		frm._imf_running = frappe
			.xcall("imogi_finance.accrual.suggest", { doc: frm.doc, find_new: find_new ? 1 : 0 })
			.then((found) => {
				if (mine !== asked) return;
				frm._imf_found = found;
				if (!quiet) take(frm, found);
				draw(frm);
			})
			.catch(() => {});
		return frm._imf_running;
	}

	function take(frm, found) {
		let changed = false;
		for (const row of frm.doc.items || []) {
			const values = found[row.name];
			if (!values) continue;
			for (const field of FIELDS) {
				if ((row[field] || null) !== (values[field] || null)) changed = true;
				row[field] = values[field];
			}
			const grid_row = frm.fields_dict.items.grid.grid_rows_by_docname[row.name];
			if (!grid_row?.grid_form) continue;
			for (const field of FIELDS) grid_row.refresh_field(field);
			grid_row.grid_form.layout?.refresh_dependency?.();
		}
		if (changed) frm.dirty();
	}

	// ---- the table
	const esc = (text) => frappe.utils.escape_html(String(text ?? ""));
	const month = (date) => (date ? moment(date).format("MMM YYYY") : "");
	const COLOUR = { Matched: "green", "Review Required": "orange", Released: "blue" };
	const NONE = "__none";

	function draw(frm) {
		const section = frm.fields_dict.items?.section?.wrapper;
		if (!section) return;
		styles();
		const draft = frm.doc.docstatus === 0;
		const items = frm.doc.items || [];
		const found = draft ? frm._imf_found || {} : {};
		const rows = items.filter((row) => cint(row.is_accrual));
		const notes = [
			...rows.filter((row) => row.accrual_note).map((row) => [row, esc(row.accrual_register || !found[row.name]?.choices?.length ? row.accrual_note : __("pilih accrual-nya, ada {0} yang masih terbuka", [found[row.name].choices.length]))]),
			...items
				.filter((row) => draft && !cint(row.is_accrual) && cint(row.accrual_skipped) && found[row.name]?.choices?.length)
				.map((row) => [row, `${__("ditandai bukan accrual")} <a href="#" data-undo="${esc(row.name)}">${__("Batalkan")}</a>`]),
			...items.filter((row) => draft && !cint(row.is_accrual) && found[row.name]?.hint).map((row) => [row, esc(found[row.name].hint)]),
		];
		let $area = section.next(".imf-accruals");
		if (!rows.length && !notes.length) return $area.remove();
		if (!$area.length) {
			$area = $(`<div class="form-section visible-section imf-accruals">
				<div class="section-head"><span class="oto-section-icon">${frappe.utils.icon("receipt", "md")}</span>${__("Accrual")}</div>
				<div class="section-body"><div class="frappe-control imf-accruals-body"></div></div></div>`).insertAfter(section);
			listen(frm, $area);
		}
		const money = (value) => format_currency(value || 0, frappe.get_doc(":Company", frm.doc.company)?.default_currency, 0);
		const line = (row) => `<tr data-row="${esc(row.name)}">
			<td>${row.idx}</td>
			<td>${draft ? chooser(row, found[row.name]?.choices || [], money) : linked("accrual-register", row.accrual_register)}</td>
			<td>${esc(String(row.accrual_type || "").replace(/ - [^-]+$/, ""))}</td>
			<td>${esc(row.service_reference)}</td>
			<td>${month(row.service_period)}</td>
			<td>${draft && row.accrual_register ? pick("realization", ["Final", "Partial"].map((v) => [v, __(v)]), row.realization) : esc(__(row.realization || ""))}</td>
			<td class="text-right">${
				draft && row.realization === "Partial" && row.accrual_register
					? `<input type="text" inputmode="decimal" class="form-control input-xs" data-set="accrual_amount" aria-label="${__("Cleared")}" value="${format_number(row.accrual_amount || 0, null, 0)}">`
					: money(row.accrual_amount)
			}</td>
			<td class="text-right">${money(row[ACTUAL[frm.doctype]])}</td>
			<td class="text-right">${row.accrual_amount ? money(row.accrual_variance) : ""}</td>
			<td>${row.accrual_matching ? `<span class="indicator-pill ${COLOUR[row.accrual_matching] || "gray"}">${__(row.accrual_matching)}</span>` : ""}</td></tr>`;
		const heads = [[__("No.")], [__("Accrual")], [__("Type")], [__("Service Reference")], [__("Period")], [__("Realization")], [__("Cleared"), 1], [__("Actual"), 1], [__("Variance"), 1], [__("Status")]];
		$area.find(".imf-accruals-body").html(
			(rows.length
				? `<div class="imf-accruals-table"><table><thead><tr>${heads.map(([label, right]) => `<th class="${right ? "text-right" : ""}">${label}</th>`).join("")}</tr></thead><tbody>${rows.map(line).join("")}</tbody></table></div>`
				: "") + notes.map(([row, note]) => `<p class="text-muted">${__("Baris {0}", [row.idx])}: ${note}</p>`).join("")
		);
	}

	const linked = (doctype, name) => (name ? `<a href="/desk/${doctype}/${encodeURIComponent(name)}">${esc(name)}</a>` : "");
	const pick = (field, options, value) =>
		`<select class="form-control input-xs" data-set="${field}">${options.map(([v, label]) => `<option value="${esc(v)}" ${v === value ? "selected" : ""}>${esc(label)}</option>`).join("")}</select>`;

	// the accruals open on the line's account and cost center, by number, name, month and what is left of them
	function chooser(row, choices, money) {
		// (the one chosen by its number only: the rest of it is in the columns beside)
		const told = (c) => [c.name, c.service_name, c.service_reference, month(c.service_period), money(c.available)].filter(Boolean).join(" · ");
		const options = choices.map((c) => [c.name, c.name === row.accrual_register ? c.name : told(c)]);
		if (row.accrual_register && !choices.some((c) => c.name === row.accrual_register)) options.unshift([row.accrual_register, row.accrual_register]);
		if (!row.accrual_register) options.unshift(["", __("Pilih accrual…")]);
		return pick("accrual_register", [...options, [NONE, __("Bukan accrual")]], row.accrual_register || "");
	}

	function listen(frm, $area) {
		const row_of = (el) => (frm.doc.items || []).find((row) => row.name === el);
		$area.on("change", "[data-set]", (e) => {
			const row = row_of(e.target.closest("tr").dataset.row);
			const { value, dataset } = e.target;
			if (!row || frm.doc.docstatus) return;
			if (dataset.set === "accrual_register") {
				const choice = frm._imf_found?.[row.name]?.choices?.find((c) => c.name === value);
				if (value === NONE) {
					clear(row);
					row.accrual_skipped = 1;
				} else if (choice) {
					const { accrual_type, service_reference, service_period } = choice;
					Object.assign(row, { is_accrual: 1, accrual_skipped: 0, accrual_type, service_reference, service_period, accrual_register: value, realization: null, accrual_amount: 0 });
				}
			} else if (dataset.set === "realization") Object.assign(row, { realization: value, accrual_amount: 0 });
			else row.accrual_amount = flt(value);
			frm.dirty();
			draw(frm);
			ask(frm);
		});
		$area.on("click", "[data-undo]", (e) => {
			e.preventDefault();
			const row = row_of(e.target.dataset.undo);
			if (!row) return;
			row.accrual_skipped = 0;
			frm.dirty();
			ask(frm, true);
		});
	}

	function styles() {
		if (document.getElementById("imf-accruals-styles")) return;
		$(`<style id="imf-accruals-styles">
			.imf-accruals > .section-body { display: block; padding: 2px var(--padding-md, 15px) 14px; }
			.imf-accruals-table { overflow-x: auto; border: 1px solid var(--border-color); border-radius: 10px; }
			.imf-accruals table { width: 100%; margin: 0; font-size: var(--text-base); white-space: nowrap; }
			.imf-accruals th { padding: 8px 10px; font-weight: 400; color: var(--text-muted); background: var(--at-sidebar-active-bg, var(--subtle-fg)); }
			.imf-accruals td { padding: 7px 10px; border-top: 1px solid var(--border-color); vertical-align: middle; }
			.imf-accruals tbody tr:first-child td { border-top: 0; }
			.imf-accruals td.text-right { font-variant-numeric: tabular-nums; }
			.imf-accruals select, .imf-accruals input { height: 28px; width: auto; }
			.imf-accruals select[data-set="accrual_register"] { width: 165px; text-overflow: ellipsis; }
			.imf-accruals input[data-set="accrual_amount"] { width: 120px; margin-left: auto; text-align: right; }
			.imf-accruals p { margin: 8px 0 0; font-size: var(--text-sm); }
		</style>`).appendTo(document.head);
	}
})();
