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
	},
});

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
		make_proposals.call(this, proposals_wrapper);
		imf_brt_watch(this.datatable, "party", proposals_wrapper);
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
						<div class="imf-rec-tx-value ${deposit ? "imf-rec-in" : "imf-rec-out"}">${deposit ? "+" : "−"}${esc(imf_brt_amount(amount))}</div>
						<div class="imf-rec-tx-left">${
							unallocated && unallocated !== amount
								? `${__("Left to match")} <b>${esc(imf_brt_amount(unallocated))}</b>`
								: deposit ? __("Money in") : __("Money out")
						}</div>
					</div>
				</div>
				<div class="imf-rec-tabs" role="tablist">${tabs}</div>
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
