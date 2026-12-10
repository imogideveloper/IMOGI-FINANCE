// ERPNext's Bank Reconciliation Tool as the other Cash & Bank pages: one label column for its header (the account,
// the statement), no "Try the new Banking module" note; its unreconciled transactions and the vouchers proposed to
// match one by the party's name (bank_reconciliation.py), a transaction's party over its description in one column
// (the room for both at 1280), amounts whole and without "Rp" (none where there is none), each column as wide as
// what it holds (the description taking the rest, on more lines only when the page is too narrow for it on one); the
// dialog wider (auto_trust CSS), its vouchers' parties whole.
// Its "Reconcile the Bank Transaction" dialog working: ERPNext builds the dialog's voucher table (Select Vouchers to
// Match) before the dialog is shown, and Frappe puts a dialog on the page only when it is shown, so the table's style
// sheet is missing and the table stays empty (the vouchers fetched, none listed). The dialog is put on the page first.
frappe.ui.form.on("Bank Reconciliation Tool", {
	setup() {
		imf_brt_steady_cards();
	},
	// (ERPNext's cards drawn again: their room given back to them)
	render_chart(frm) {
		frm.get_field("reconciliation_tool_cards").$wrapper.css("min-height", "");
	},
	refresh(frm) {
		frm.set_intro("");
		window.auto_trust?.align_label_column?.(frm);
		// (its tables in ERPNext's bundle, loaded on refresh)
		frappe.require("bank-reconciliation-tool.bundle.js", imf_brt_patch);
		imf_brt_fill_closing(frm);
	},
	bank_account(frm) {
		imf_brt_fill_closing(frm);
	},
	bank_statement_to_date(frm) {
		imf_brt_fill_closing(frm);
	},
});

// "Closing Balance as per Bank Statement" taken from the statement that was imported.
//
// ERPNext leaves that field an empty input and nothing ever fills it, while the "Difference" card is that field minus
// the ERP balance -- so a tool nobody has typed into reports the entire bank balance as a difference (Rp 0,00 against
// Rp 284.696.072,53). The figure it is asking for is already in the house: the balance the imported statement ends at.
//
// What the user typed is never overwritten: the fill only happens while the field holds nothing, or still holds the
// number this put there. The field keeps saying where its number came from, because a figure that appears on its own
// and cannot be traced is worse than an empty box.
function imf_brt_fill_closing(frm) {
	const bank_account = frm.doc.bank_account;
	const to_date = frm.doc.bank_statement_to_date;
	const key = `${bank_account}|${to_date}`;
	if (!bank_account || !to_date || frm.__imf_closing_key === key) return;

	const typed = flt(frm.doc.bank_statement_closing_balance);
	if (typed && typed !== flt(frm.__imf_closing_value)) return;
	frm.__imf_closing_key = key;

	frappe
		.xcall("imogi_finance.bank_reconciliation.statement_balance", { bank_account, to_date })
		.then((found) => {
			// (the account or the date moved on while the server was answering: that answer is no longer the one)
			if (frm.__imf_closing_key !== key) return;
			if (!found) {
				frm.set_df_property(
					"bank_statement_closing_balance",
					"description",
					__("Belum ada statement yang diimpor untuk rekening dan tanggal ini — isi saldo akhirnya sendiri.")
				);
				return;
			}
			frm.__imf_closing_value = found.closing;
			frm.set_df_property("bank_statement_closing_balance", "description", imf_brt_closing_note(found));
			if (flt(frm.doc.bank_statement_closing_balance) !== flt(found.closing)) {
				frm.set_value("bank_statement_closing_balance", found.closing);
			}
		});
}

// where the number came from, and -- when the tool is comparing two different days -- that it is doing so
function imf_brt_closing_note(found) {
	const as_on = frappe.format(found.to_date, { fieldtype: "Date" });
	const source = __("Saldo akhir {0} menurut {1}.", [
		as_on,
		`<a href="/desk/bank-statement-import/${encodeURIComponent(found["import"])}">${frappe.utils.escape_html(found["import"])}</a>`,
	]);
	if (found.same_day) return source;
	return `${source} <span style="color:var(--orange-600,#b45309)">${__(
		"Dibandingkan dengan saldo ERP per tanggal lain, jadi selisihnya termasuk transaksi setelah {0}.",
		[as_on]
	)}</span>`;
}

// the cards kept while ERPNext works them out again: it empties them, asks the server for the balances and only then
// draws them, the table moving up by their height and back meanwhile (a flicker). The last ones are put back until
// the new ones replace them, in their room.
function imf_brt_steady_cards() {
	const handlers = frappe.ui.form.handlers["Bank Reconciliation Tool"]?.make_reconciliation_tool;
	if (!handlers || handlers.imf_steady) return;
	handlers.imf_steady = true;
	handlers.forEach((handler, index) => {
		handlers[index] = function (frm, ...args) {
			const $cards = frm.get_field("reconciliation_tool_cards")?.$wrapper;
			if ($cards?.children().length) $cards.css("min-height", `${$cards.outerHeight()}px`);
			const $last = $cards?.children().detach();
			const result = handler.call(this, frm, ...args);
			if ($last?.length && !$cards.children().length) $cards.append($last);
			return result;
		};
	});
}

// an amount as the bank's statement has it: whole rupiah unless it has sen; none for none
const imf_brt_amount = (value) => (flt(value) ? format_number(value, null, Math.round(flt(value) * 100) % 100 ? 2 : 0) : "");

function imf_brt_patch() {
	const ns = erpnext.accounts?.bank_reconciliation;
	if (!ns?.DataTableManager || !ns?.DialogManager || ns.imf_patched) return;
	ns.imf_patched = true;
	const esc = frappe.utils.escape_html;

	// ---- the unreconciled transactions ----
	imf_brt_cost_center_on_journal(ns);

	const table = ns.DataTableManager.prototype;
	table.get_dt_columns = function () {
		this.columns = [
			{ name: __("Date"), editable: false, width: 100, format: frappe.form.formatters.Date },
			{ id: "description", name: __("Party / Description"), editable: false, width: 300 },
			{ name: __("Deposit"), editable: false, width: 100, align: "right" },
			{ name: __("Withdrawal"), editable: false, width: 100, align: "right" },
			{ name: __("Unallocated"), editable: false, width: 100, align: "right" },
			{ name: __("Reference"), editable: false, width: 120 },
			{ name: __("Actions"), editable: false, sortable: false, focusable: false, dropdown: false, width: 80 },
		];
	};
	table.format_row = function (row) {
		const party = row.party_name || row.bank_party_name || row.party || "";
		return [
			row.date,
			// (the party's type and id on hover)
			(party ? `<div class="imf-line imf-brt-party" title="${esc([row.party_type, row.party].filter(Boolean).join(": "))}">${esc(party)}</div>` : "") +
				`<div class="imf-line imf-brt-desc">${esc(row.description || "")}</div>`,
			flt(row.deposit) ? `<span class="text-success">${imf_brt_amount(row.deposit)}</span>` : "",
			flt(row.withdrawal) ? `<span class="text-danger">${imf_brt_amount(row.withdrawal)}</span>` : "",
			imf_brt_amount(row.unallocated_amount),
			row.reference_number,
			`<button class="btn btn-primary btn-xs center" data-name="${row.name}">${__("Actions")}</button>`,
		];
	};
	const make_table = table.get_datatable;
	table.get_datatable = function () {
		// (shown once fitted, not drawn as ERPNext has it first and then again)
		this.$reconciliation_tool_dt.addClass("imf-brt-fitting");
		make_table.call(this);
		imf_brt_watch(this.datatable, "description", this.$reconciliation_tool_dt);
	};
	const update_cards = table.update_dt_cards;
	table.update_dt_cards = function (bank_transaction) {
		const result = update_cards.call(this, bank_transaction);
		imf_brt_fit(this.datatable, "description");
		return result;
	};

	// ---- the dialog's proposed vouchers ----
	const dialog = ns.DialogManager.prototype;
	dialog.get_dt_columns = function () {
		this.columns = [
			{ name: __("Document Type"), editable: false, width: 120 },
			{
				name: __("Document Name"),
				editable: false,
				width: 140,
				format: (value, row) => frappe.form.formatters.Link(value, { options: row[2].content }),
			},
			{ name: __("Reference Date"), editable: false, width: 110, format: frappe.form.formatters.Date },
			{ name: __("Remaining"), editable: false, width: 110, align: "right" },
			{ name: __("Reference"), editable: false, width: 120 },
			{ id: "party", name: __("Party"), editable: false, width: 150 },
		];
	};
	dialog.format_row = function (row) {
		// the cell below is the amount written out for reading; the number behind it is kept so the
		// selection can be totalled without parsing thousands separators back out of the text
		(this.imf_amounts ||= {})[`${row.doctype}|${row.name}`] = flt(row.paid_amount);
		return [
			row.doctype,
			row.name,
			row.reference_date || row.posting_date,
			imf_brt_amount(row.paid_amount),
			row.reference_no,
			row.party_name || row.party || "",
		];
	};
	const show = dialog.show_dialog;
	dialog.show_dialog = function (...args) {
		const result = show.apply(this, args);
		imf_rec_dialog(this);
		return result;
	};
	// ERPNext's own get_selected_attributes() (dialog_manager.js) reads which
	// voucher kinds to look in from the DOM, by a ".checkbox" wrapper class:
	// `this.dialog.$wrapper.find(".checkbox input")`. imf_rec_render() below
	// replaces those checkboxes with its own ".imf-rec-switch" toggles (and
	// hides the ".checkbox"-wrapped originals via "imf-rec-hidden") so they
	// look right, but that wrapper class is exactly what the original method
	// keys off - with none of it left in the DOM, get_selected_attributes()
	// always finds nothing, update_options() always calls
	// get_linked_vouchers([]), and "Match against voucher" always shows "No
	// Matching Vouchers Found" regardless of amount, date range, or which
	// switches are on. Reading each Check field's actual current value
	// instead of a DOM selector sidesteps the markup entirely - correct no
	// matter how the field is styled, and picks up new voucher kinds ERPNext
	// might add the same way imf_rec_render's own switch list already does.
	dialog.get_selected_attributes = function () {
		return this.dialog.$wrapper
			.find('.frappe-control[data-fieldtype="Check"]')
			.toArray()
			.map((el) => el.dataset.fieldname)
			.filter((fieldname) => fieldname && this.dialog.get_value(fieldname));
	};
	const make_proposals = dialog.get_datatable;
	dialog.get_datatable = function (proposals_wrapper) {
		if (!this.dialog.$wrapper.get(0).isConnected) this.dialog.$wrapper.appendTo(document.body);
		proposals_wrapper.addClass("imf-brt-fitting");
		// a fresh answer from the server (a switch toggled, a date changed): keep it whole and start
		// over -- ERPNext empties checkMap on that refresh, so a choice made against the old list
		// could not have been honoured anyway
		if (this.data !== this.imf_shown) {
			this.imf_all = this.data;
			this.imf_picked = new Map();
			this.imf_pager = { index: 0, query: "" };
		}
		const draw = function (wrapper) {
			make_proposals.call(this, wrapper);
			imf_brt_watch(this.datatable, "party", wrapper);
			imf_rec_watch_selection(this);
		};
		imf_page_controls(this, proposals_wrapper, draw);
	};

	// ERPNext's match() reads the ticked rows out of the table -- `rowmanager.checkMap` against
	// `datamanager.rows` -- and the table now holds one page of twenty. Ticking vouchers on page 1
	// and pressing Reconcile from page 2 would have sent page 2's and dropped the rest, with no error
	// and a transaction left part matched. The choice is taken from where it is kept whole.
	const match = dialog.match;
	dialog.match = function (...args) {
		const picked = this.imf_picked;
		if (!picked?.size) return match.apply(this, args);
		const vouchers = [...picked.values()].map((row) => ({
			payment_doctype: row[0],
			payment_name: row[1],
			// the same cell ERPNext would have read, so what reaches the server is unchanged
			amount: row[3],
		}));
		return frappe.call({
			method: "erpnext.accounts.doctype.bank_reconciliation_tool.bank_reconciliation_tool.reconcile_vouchers",
			args: { bank_transaction_name: this.bank_transaction.name, vouchers: vouchers },
			callback: (response) => {
				frappe.show_alert(__("Bank Transaction {0} Matched", [this.bank_transaction.name]));
				this.update_dt_cards(response.message);
				this.dialog.hide();
			},
		});
	};
}

// a table fitted now, again when its box changes size (the page resized, the dialog shown) and once the web font is in
function imf_brt_watch(datatable, flex_id, $holder) {
	if (!datatable) return $holder?.removeClass("imf-brt-fitting");
	// (shown only once fitted: a table not on the page yet, the dialog's before it is shown, is fitted, and shown, when
	// it is)
	const run = () => imf_brt_fit(datatable, flex_id) && $holder?.removeClass("imf-brt-fitting");
	const fit = frappe.utils.debounce(run, 60);
	if (!datatable.imf_observer) {
		datatable.imf_observer = new ResizeObserver(fit);
		datatable.imf_observer.observe(datatable.wrapper);
	}
	// (on the next frame, ERPNext's drawing done)
	requestAnimationFrame(run);
	document.fonts?.ready.then(fit);
}

// each column as wide as its widest text on one line (its header's too); the flexible one (the description, a
// voucher's party) taking the rest of the box, on more lines only when the box is too narrow for it on one
function imf_brt_fit(datatable, flex_id) {
	if (!datatable?.wrapper?.offsetParent) return false;
	const need_of = (el) => {
		const probe = document.createElement("span");
		probe.style.cssText = "position: absolute; visibility: hidden; white-space: nowrap;";
		// (the text shown: not the header's hidden column menu)
		const shown = el.cloneNode(true);
		shown.querySelectorAll(".dt-dropdown, .dt-dropdown__list, .dropdown-menu").forEach((menu) => menu.remove());
		const button = shown.querySelector(".btn");
		// (a cell of lines, the party over the description: its widest line)
		const lines = [...shown.querySelectorAll(".imf-line")];
		const texts = lines.length ? lines.map((line) => line.outerHTML) : [button ? button.outerHTML : frappe.utils.escape_html(shown.textContent.replace(/\s+/g, " ").trim())];
		const style = getComputedStyle(el);
		let width = 0;
		for (const html of texts) {
			probe.innerHTML = html;
			probe.querySelectorAll(".imf-line").forEach((line) => (line.style.display = "inline"));
			el.appendChild(probe);
			width = Math.max(width, probe.getBoundingClientRect().width);
			probe.remove();
		}
		return width + parseFloat(style.paddingLeft || 0) + parseFloat(style.paddingRight || 0);
	};
	const widest = (selector) => Math.max(0, ...[...datatable.wrapper.querySelectorAll(selector)].map(need_of));
	const columns = datatable.getColumns();
	// (the row number too: "1…" at row 10)
	const shown = columns.map((column, index) => (column.id === "_checkbox" ? null : index)).filter((index) => index !== null);
	const need = {};
	for (const index of shown) {
		// (+ its 1px borders, the cell being border-box, and 2px to spare)
		need[index] = Math.ceil(Math.max(widest(`.dt-cell__content--col-${index}`), widest(`.dt-cell__content--header-${index}`))) + 4;
	}
	const flex = columns.findIndex((column) => column.id === flex_id);
	if (flex < 0) return false;
	const checkbox = columns.find((column) => column.id === "_checkbox");
	// (the table's box: its wrapper's width, not its scroll area's, as wide as the columns first drawn; less the
	// scroll area's scrollbar, if any)
	const scrollable = datatable.wrapper.querySelector(".dt-scrollable");
	const scrollbar = scrollable ? scrollable.offsetWidth - scrollable.clientWidth : 0;
	const box = datatable.wrapper.clientWidth - scrollbar - (checkbox ? checkbox.width + 1 : 0) - 2;
	const others = shown.filter((index) => index !== flex).reduce((sum, index) => sum + need[index] + 1, 0);
	const wrap = others + need[flex] + 1 > box;
	const width = { ...need, [flex]: wrap ? Math.max(200, box - others - 1) : box - others - 1 };
	for (const index of shown) {
		if (Math.abs(width[index] - (columns[index].width || 0)) < 1) continue;
		columns[index].width = width[index];
		datatable.columnmanager.setColumnWidth(index, width[index]);
		datatable.columnmanager.setColumnHeaderWidth(index);
	}
	// (as tall as its lines: the party over the description, each on more lines when wrapped; each row as tall as its
	// own, imf_brt_row_heights)
	datatable.style.setStyle(`.dt-cell__content--col-${flex}`, wrap
		? { whiteSpace: "normal", overflowWrap: "anywhere", textOverflow: "clip", height: "auto", lineHeight: "20px" }
		: { whiteSpace: "nowrap", overflowWrap: "normal", textOverflow: "clip", height: "auto", lineHeight: "20px" });
	imf_brt_row_heights(datatable, flex, width[flex], wrap);
	datatable.style?.setBodyStyle?.();
	return true;
}


// each row as tall as its flexible cell's lines (Frappe's table draws every row at one height, the tallest's: rows
// of one line left as tall as one of five). Its rows drawn by its HyperList with a height each, the list's own way.
function imf_brt_row_heights(datatable, flex, width, wrap) {
	const body = datatable.bodyRenderer;
	// (a cell of the column as drawn: its width, padding and font, its lines wrapped as the column's are)
	const probe = document.createElement("div");
	probe.className = "dt-cell__content";
	probe.style.cssText = `position: absolute; visibility: hidden; top: 0; left: 0; box-sizing: border-box; width: ${width}px; height: auto; line-height: 20px; white-space: ${wrap ? "normal" : "nowrap"}; overflow-wrap: ${wrap ? "anywhere" : "normal"};`;
	const height_of = (row) => {
		probe.innerHTML = row[flex]?.content ?? "";
		return Math.max(35, Math.ceil(probe.getBoundingClientRect().height) + 2);
	};
	if (!body.imf_render_rows) {
		body.imf_render_rows = body.renderRows;
		body.renderRows = function (rows) {
			// (the first drawing, or none to draw: ERPNext's own)
			if (!this.hyperlist || !rows.length) return this.imf_render_rows(rows);
			this.visibleRows = rows;
			this.visibleRowIndices = rows.map((row) => row.meta.rowIndex);
			this.instance.noData = false;
			const shown = new Set(this.visibleRowIndices);
			const order = this.datamanager.rowViewOrder.filter((index) => shown.has(index));
			(datatable.bodyScrollable || datatable.wrapper).appendChild(probe);
			const heights = order.map((index) => height_of(this.datamanager.getRow(index)));
			probe.remove();
			const style = getComputedStyle(this.bodyScrollable);
			this.hyperlist.refresh(this.bodyScrollable, {
				width: style.width,
				height: style.height,
				itemHeight: heights,
				total: order.length,
				generate: (index) => {
					const holder = document.createElement("div");
					const row = this.datamanager.getRow(order[index]);
					holder.innerHTML = this.rowmanager.getRowHTML(row, row.meta);
					const element = holder.children[0];
					element.style.height = `${heights[index]}px`;
					element.querySelectorAll(".dt-cell").forEach((cell) => (cell.style.height = `${heights[index]}px`));
					return element;
				},
				afterRender: () => this.restoreState(),
			});
			this.renderFooter();
		};
	}
	if (datatable.options.cellHeight !== 35) {
		datatable.options.cellHeight = 35;
		datatable.style.setCellHeight();
	}
	body.renderRows(body.getRowsToRender());
}

// ---- the "Reconcile the Bank Transaction" dialog, Fluent-style -------------------------------------------------------
// On top, the transaction (its date, description, amount in or out, what is left to match) in place of ERPNext's
// Transaction Details at the bottom; its action as a tab list (Match against voucher / Create voucher / Update bank
// transaction) in place of the Action select; the voucher filters as switches (one per kind of voucher, and "Exact
// amount only"), in place of ERPNext's checkboxes, which they set (so ERPNext fetches the vouchers again);
// the primary button named by the action.
const IMF_REC_ACTIONS = [
	["Match Against Voucher", __("Match against voucher"), __("Reconcile")],
	["Create Voucher", __("Create voucher"), __("Create voucher")],
	["Update Bank Transaction", __("Update bank transaction"), __("Update")],
];

function imf_rec_dialog(manager) {
	const dialog = manager.dialog;
	if (!dialog) return;
	if (!dialog.imf_rec) {
		dialog.imf_rec = true;
		dialog.$wrapper.addClass("imf-rec-dialog");
		// (drawn again each time it is shown: another transaction's values set just before)
		dialog.$wrapper.on("shown.bs.modal", () => imf_rec_render(manager));
		const action = dialog.fields_dict.action;
		const onchange = action.df.onchange;
		action.df.onchange = function () {
			onchange?.apply(this, arguments);
			imf_rec_render(manager);
		};
	}
	imf_rec_render(manager);
}

function imf_rec_render(manager) {
	const dialog = manager.dialog;
	const esc = frappe.utils.escape_html;
	const tx = manager.bank_transaction;
	const $body = $(dialog.body);
	const action = dialog.get_value("action") || "Match Against Voucher";

	// the transaction and the action
	$body.find(".imf-rec-head").remove();
	if (tx) {
		const deposit = flt(tx.deposit);
		const amount = deposit || flt(tx.withdrawal);
		const unallocated = flt(tx.unallocated_amount);
		// What the person is working against. A transaction already part matched has less left
		// than it is worth, and that remainder is the figure they are trying to account for --
		// the full amount in the headline with the remainder in small print had it backwards.
		const base = unallocated || amount;
		const tabs = IMF_REC_ACTIONS.map(
			([value, label]) =>
				`<button type="button" role="tab" class="imf-rec-tab" data-action="${esc(value)}" aria-selected="${value === action}">${esc(label)}</button>`
		).join("");
		const $head = $(`
			<div class="imf-rec-head">
				<div class="imf-rec-tx">
					<div class="imf-rec-tx-text">
						<div class="imf-rec-tx-date">${esc(frappe.datetime.str_to_user(tx.date))}</div>
						<div class="imf-rec-tx-desc">${esc(tx.description || "")}</div>
					</div>
					<div class="imf-rec-tx-amount">
						<div class="imf-rec-tx-value ${deposit ? "imf-rec-in" : "imf-rec-out"}">${deposit ? "+" : "−"}${esc(imf_brt_amount(base))}</div>
						<div class="imf-rec-tx-left">${
							base !== amount
								? `${__("of")} <b>${esc(imf_brt_amount(amount))}</b>`
								: deposit ? __("Money in") : __("Money out")
						}</div>
					</div>
				</div>
				<div class="imf-rec-tabs">
					<div class="imf-rec-tablist" role="tablist">${tabs}</div>
					<div class="imf-rec-selected" role="status" aria-live="polite" hidden></div>
				</div>
			</div>`);
		$head.find(".imf-rec-tab").on("click", function () {
			dialog.set_value("action", $(this).attr("data-action"));
		});
		// (a voucher to create: its kind as switches, one on at a time, in place of the Document Type select: another
		// one on, the other off; the one on not turned off)
		if (action === "Create Voucher") {
			const kinds = (dialog.fields_dict.document_type?.df.options || "").split("\n").filter(Boolean);
			const kind = dialog.get_value("document_type");
			const $kinds = $(`<div class="imf-rec-filter imf-rec-kinds">
				<div class="imf-rec-filter-label">${__("Create")}</div>
				<div class="imf-rec-switches" role="radiogroup" aria-label="${esc(__("Voucher to create"))}">${kinds
					.map((value) => `<label class="imf-rec-switch">
						<input type="checkbox" role="switch" data-kind="${esc(value)}" ${value === kind ? "checked" : ""}>
						<span class="imf-rec-switch-track" aria-hidden="true"></span>
						<span>${esc(__(value))}</span>
					</label>`)
					.join("")}</div>
			</div>`);
			$kinds.find("input").on("change", function () {
				if (!this.checked) {
					this.checked = true;
					return;
				}
				dialog.set_value("document_type", this.dataset.kind).then(() => imf_rec_render(manager));
			});
			$head.append($kinds);
		}
		$body.prepend($head);
		imf_rec_selection(manager);
	}
	// (ERPNext's Action / Document Type section: in the tabs and switches above)
	dialog.fields_dict.action?.$wrapper.closest(".form-section").addClass("imf-rec-hidden");
	dialog.fields_dict.date?.$wrapper.closest(".form-section").addClass("imf-rec-hidden");
	// (the first section under the tabs without its own rule: the tabs' line is its edge)
	requestAnimationFrame(() => {
		const $sections = $body.find(".form-section").removeClass("imf-rec-flush");
		$sections.filter(":visible").first().addClass("imf-rec-flush");
	});
	const primary = IMF_REC_ACTIONS.find(([value]) => value === action)?.[2];
	if (primary) dialog.get_primary_btn().text(primary);

	// the voucher filters, over the vouchers (ERPNext's Filters section, its checkboxes, hidden: set by the chips)
	const $section = dialog.fields_dict.exact_match?.$wrapper.closest(".form-section");
	const $vouchers = dialog.fields_dict.payment_proposals?.$wrapper.closest(".form-section");
	if (!$section?.length || !$vouchers?.length) return;
	$section.addClass("imf-rec-hidden");
	$vouchers.find(".imf-rec-filter").remove();
	$vouchers.find(".section-head").first().text(__("Vouchers to match"));
	const checks = $section
		.find('.frappe-control[data-fieldtype="Check"]')
		.toArray()
		.map((el) => el.dataset.fieldname)
		.filter((fieldname) => fieldname && fieldname !== "exact_match");
	// (each kind of voucher a switch, as "Exact amount only": on, its vouchers looked in)
	const toggle = (fieldname, label) => `<label class="imf-rec-switch">
			<input type="checkbox" role="switch" data-fieldname="${esc(fieldname)}" ${dialog.get_value(fieldname) ? "checked" : ""}>
			<span class="imf-rec-switch-track" aria-hidden="true"></span>
			<span>${esc(label)}</span>
		</label>`;
	const kinds = checks.map((fieldname) => toggle(fieldname, __(dialog.fields_dict[fieldname]?.df.label || fieldname))).join("");
	// (two rows, each named: the kinds looked in, the amount matched)
	const $filter = $(`
		<div class="imf-rec-filter">
			<div class="imf-rec-filter-label">${__("Look in")}</div>
			<div class="imf-rec-switches" role="group" aria-label="${esc(__("Vouchers to look in"))}">${kinds}</div>
			<div class="imf-rec-filter-label">${__("Amount")}</div>
			<div class="imf-rec-switches">${toggle("exact_match", __("Exact amount only"))}</div>
		</div>`);
	$filter.find(".imf-rec-switch input").on("change", function () {
		dialog.set_value(this.dataset.fieldname, this.checked ? 1 : 0);
	});
	// (in the vouchers' own column, over their table: both at its edges)
	dialog.fields_dict.payment_proposals.$wrapper.before($filter);
}


// ---- what the ticked vouchers come to ----
//
// The table says "2 rows selected" in a toast at its own foot, which on a list of twenty-five vouchers is
// below the fold -- the one place the person ticking rows is not looking. That toast is turned off and the
// count said again on the tab row instead, beside the transaction, together with what those rows add up to.
//
// The transaction's own amount then counts down as rows are ticked, so the question being asked here -- is
// this transaction covered yet -- is answered by reading one number instead of adding up a column by eye.
// It turns green on nothing left and amber once the ticked rows exceed the transaction.
function imf_rec_watch_selection(manager) {
	const datatable = manager.datatable;
	const rows = datatable?.rowmanager;
	imf_rec_selection(manager);
	if (!rows || rows.imf_watched) return;
	rows.imf_watched = true;
	// checkRow() and checkAll() both end in showCheckStatus(), so wrapping it covers every way a row is
	// ticked: the checkbox, the header's select-all, and a shift-click over a range
	datatable.options.checkedRowStatus = false;
	rows.options.checkedRowStatus = false;
	const status = rows.showCheckStatus.bind(rows);
	rows.showCheckStatus = function () {
		status();
		imf_page_sync(manager);
		imf_rec_selection(manager);
	};
	datatable.bodyRenderer?.clearToastMessage?.();
}

// ---- a page of vouchers at a time ----
//
// Every candidate the server found used to go into the table at once (2,322 on one otoexpert
// transaction), and the header's select-all ticked all of them in a single click. The table is now
// handed one page; everything below exists to keep that from costing correctness.
const IMF_REC_PAGE = 20;

function imf_page(manager) {
	return (manager.imf_pager ||= { index: 0, query: "" });
}

// a voucher is itself, on whichever page it was ticked: a row index is not an identity
function imf_page_key(row) {
	return `${row[0]}|${row[1]}`;
}

// the whole answer from the server, narrowed by the search box -- never by the table, which holds
// one page and so could only ever search one page
function imf_page_rows(manager) {
	const all = manager.imf_all || [];
	const query = imf_page(manager).query.trim().toLowerCase();
	if (!query) return all;
	return all.filter((row) => row.some((cell) => String(cell ?? "").toLowerCase().includes(query)));
}

// hand the table the current page, then put back the ticks that belong to it
function imf_page_show(manager, wrapper, draw) {
	const rows = imf_page_rows(manager);
	const state = imf_page(manager);
	const pages = Math.max(1, Math.ceil(rows.length / IMF_REC_PAGE));
	state.index = Math.min(Math.max(state.index, 0), pages - 1);
	manager.imf_shown = rows.slice(state.index * IMF_REC_PAGE, (state.index + 1) * IMF_REC_PAGE);
	manager.data = manager.imf_shown;
	draw.call(manager, wrapper);
	imf_page_restore(manager);
	return { total: rows.length, pages };
}

// (quietly: ticking a row fires showCheckStatus, and reading the table back while it is being
// restored would take "not ticked yet" for "unticked by the person" and empty the Map)
function imf_page_restore(manager) {
	const rows = manager.datatable?.rowmanager;
	const picked = manager.imf_picked;
	if (!rows || !picked?.size) return;
	manager.imf_quiet = true;
	(manager.imf_shown || []).forEach((row, index) => {
		if (picked.has(imf_page_key(row))) rows.checkRow(index);
	});
	manager.imf_quiet = false;
}

// what is ticked on this page, written into the choice that spans all of them
function imf_page_sync(manager) {
	if (manager.imf_quiet) return;
	const picked = (manager.imf_picked ||= new Map());
	// getCheckedRows() walks checkMap with for...in, so these are STRING keys ("0", "4").
	// ERPNext only ever uses them to subscript an array, where that makes no difference;
	// asked of a Set against the numeric index below, it would never match once.
	const checked = new Set(
		(manager.datatable?.rowmanager?.getCheckedRows?.() || []).map(Number)
	);
	(manager.imf_shown || []).forEach((row, index) => {
		const key = imf_page_key(row);
		if (checked.has(index)) picked.set(key, row);
		else picked.delete(key);
	});
}

function imf_page_controls(manager, wrapper, draw) {
	const esc = frappe.utils.escape_html;
	const state = imf_page(manager);
	const { total, pages } = imf_page_show(manager, wrapper, draw);
	wrapper.siblings(".imf-rec-pager").remove();

	const first = total ? state.index * IMF_REC_PAGE + 1 : 0;
	const last = Math.min((state.index + 1) * IMF_REC_PAGE, total);
	const $pager = $(`
		<div class="imf-rec-pager">
			<input type="search" class="imf-rec-search" placeholder="${esc(__("Search vouchers"))}" value="${esc(state.query)}">
			<div class="imf-rec-pager-count">${esc(
				total ? __("{0}-{1} of {2}", [first, last, total]) : __("No voucher matches that search")
			)}</div>
			<div class="imf-rec-pager-buttons">
				<button type="button" class="btn btn-xs" data-page="prev" ${state.index === 0 ? "disabled" : ""}>${esc(__("Previous"))}</button>
				<span class="imf-rec-pager-page">${esc(__("Page {0} of {1}", [state.index + 1, pages]))}</span>
				<button type="button" class="btn btn-xs" data-page="next" ${state.index >= pages - 1 ? "disabled" : ""}>${esc(__("Next"))}</button>
			</div>
		</div>`);
	wrapper.after($pager);

	$pager.find("[data-page]").on("click", function () {
		state.index += this.dataset.page === "next" ? 1 : -1;
		imf_page_controls(manager, wrapper, draw);
	});
	// (the pager is drawn again on every keystroke, so the box is put back focused and at the caret)
	$pager.find(".imf-rec-search").on("input", function () {
		state.query = this.value;
		state.index = 0;
		const at = this.selectionStart;
		imf_page_controls(manager, wrapper, draw);
		const $next = wrapper.siblings(".imf-rec-pager").find(".imf-rec-search");
		$next.trigger("focus");
		$next.get(0)?.setSelectionRange?.(at, at);
	});
	imf_rec_selection(manager);
}

function imf_rec_selection(manager) {
	const esc = frappe.utils.escape_html;
	const $head = $(manager.dialog?.body).find(".imf-rec-head");
	const $value = $head.find(".imf-rec-tx-value");
	const $note = $head.find(".imf-rec-tx-left");
	const $selected = $head.find(".imf-rec-selected");
	if (!$value.length) return;
	// the wording the header was drawn with, to put back once nothing is selected
	if ($note.data("imf-rest") === undefined) $note.data("imf-rest", $note.html());

	const tx = manager.bank_transaction || {};
	const deposit = flt(tx.deposit);
	// the same figure the header was drawn with: what is left to match, not the whole transaction
	const amount = flt(tx.unallocated_amount) || deposit || flt(tx.withdrawal);
	// the choice as WE hold it, which spans every page; the table knows only the one it shows
	const picked = manager.imf_picked || new Map();
	const amounts = manager.imf_amounts || {};
	let total = 0;
	picked.forEach((row) => {
		total += flt(amounts[imf_page_key(row)]);
	});

	$value.removeClass("imf-rec-zero imf-rec-over");
	$selected.removeClass("imf-rec-selected-over");
	if (!picked.size) {
		$value.text(`${deposit ? "+" : "\u2212"}${imf_brt_amount(amount)}`);
		$note.html($note.data("imf-rest"));
		$selected.prop("hidden", true).empty();
		return;
	}

	const left = amount - total;
	const gap = Math.abs(left);
	// what is left, in the transaction's own direction -- which flips when more is ticked than it holds
	const plus = left >= 0 ? !!deposit : !deposit;
	// (imf_brt_amount writes nothing for 0, which is right in a table cell and wrong as the headline)
	$value.text(left ? `${plus ? "+" : "\u2212"}${imf_brt_amount(gap)}` : format_number(0, null, 0));
	if (!left) $value.addClass("imf-rec-zero");
	else if (left < 0) $value.addClass("imf-rec-over");
	$note.html(
		left > 0
			? `${__("Left of")} <b>${esc(imf_brt_amount(amount))}</b>`
			: left < 0
			? `${__("Over by")} <b>${esc(imf_brt_amount(gap))}</b>`
			: `<b>${esc(__("Matched exactly"))}</b>`
	);
	const label = picked.size === 1 ? __("1 row selected") : __("{0} rows selected", [picked.size]);
	// ticked past what the transaction has left: said where the figure is, rather than left to be
	// worked out from a headline that has quietly changed sign
	const warning = left < 0 ? ` \u00b7 <b>${esc(__("more than this transaction"))}</b>` : "";
	if (left < 0) $selected.addClass("imf-rec-selected-over");
	$selected.prop("hidden", false).html(`${esc(label)} \u00b7 <b>${esc(imf_brt_amount(total))}</b>${warning}`);
}


// ---- a cost center on the Journal Entry made from a bank transaction ----
//
// ERPNext's "Create Voucher" dialog has a Cost Center field, but it is shown for a Payment Entry only
// (depends_on in dialog_manager.js) and its create_journal_entry_bts takes no such argument: both lines of the
// Journal Entry get the company's default cost center, full stop. This company keeps a cost center per outlet and
// has set no default, so booking a bank charge -- a Profit and Loss account -- failed outright: "Cost Center is
// required for 'Profit and Loss' account".
//
// The field is therefore shown for a Journal Entry too, and the call routed to our own version, which fills it in.
// It is required only while the chosen account is a Profit and Loss one, because that is exactly when the ledger
// insists on it; a transfer between balance-sheet accounts is left alone.
function imf_brt_cost_center_on_journal(ns) {
	const journal = ns.voucher_types?.["Journal Entry"];
	if (journal && !journal.imf_cost_center) {
		ns.voucher_types["Journal Entry"] = {
			...journal,
			imf_cost_center: true,
			create(dm, values, allow_edit) {
				return frappe.xcall("imogi_finance.bank_reconciliation.create_journal_entry_bts", {
					bank_transaction_name: dm.bank_transaction.name,
					reference_number: values.reference_number,
					reference_date: values.reference_date,
					party_type: values.party_type,
					party: values.party,
					posting_date: values.posting_date,
					mode_of_payment: values.mode_of_payment,
					entry_type: values.journal_entry_type,
					second_account: values.second_account,
					cost_center: values.cost_center,
					allow_edit: allow_edit,
				});
			},
		};
	}

	// the dialog is built once per DialogManager, before this runs for the first transaction, so the field is
	// adjusted when the dialog is opened rather than when it is made
	const manager = ns.DialogManager.prototype;
	if (manager.imf_cost_center) return;
	manager.imf_cost_center = true;
	const show_dialog = manager.show_dialog;
	manager.show_dialog = function (...args) {
		imf_brt_cost_center_field(this);
		return show_dialog.apply(this, args);
	};
}

function imf_brt_cost_center_field(dm) {
	const field = dm.dialog?.fields_dict?.cost_center;
	if (!field || dm.__imf_cost_center) return;
	dm.__imf_cost_center = true;

	field.df.depends_on =
		"eval:doc.action=='Create Voucher' && ['Payment Entry','Journal Entry'].includes(doc.document_type)";

	// (the account's own handler kept: this one only asks whether a cost center has become necessary)
	const account = dm.dialog.fields_dict.second_account;
	const previous = account.df.onchange;
	account.df.onchange = function (...args) {
		previous?.apply(this, args);
		imf_brt_cost_center_needed(dm);
	};
	// (only the depends_on needs re-evaluating; a full refresh would rebuild the open dialog)
	dm.dialog.refresh_dependency();
}

function imf_brt_cost_center_needed(dm) {
	const account = dm.dialog.get_value("second_account");
	const set = (reqd, description) => {
		dm.dialog.set_df_property("cost_center", "reqd", reqd);
		dm.dialog.set_df_property("cost_center", "description", description);
	};
	if (!account) return set(0, "");
	frappe.db.get_value("Account", account, "report_type").then(({ message }) => {
		if (dm.dialog.get_value("second_account") !== account) return;
		if (message?.report_type !== "Profit and Loss") return set(0, "");
		set(1, __("Akun laba rugi: buku besar menolak jurnal tanpa cost center."));
	});
}
