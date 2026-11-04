// ERPNext's Bank Statement Import, as the other Cash & Bank forms: one label column for the whole form, the file by its
// name (not its /private/files/ path, cut short). A bank's own file (read into the import's table by bank_statement.py)
// previewed as it will be imported: its account details; Sr. No, Tanggal Transaksi, Keterangan, Deposit, Withdrawal,
// Bank Account, Balance (the bank's running balance) (imf_bsi_bank_preview);
// any other file in ERPNext's preview, each column as wide as what it holds (ERPNext gives each 120px): narrower than
// the form, the description takes the rest; wider, the description on more lines, the others whole on one; the Bank
// Account column (the same on every line) not shown. Only what needs a look is shown as a warning: not ERPNext's
// "Mapping column X to field Y" for every column mapped (its Errors and Warnings section and the preview's Show
// Warnings button gone with them).
frappe.ui.form.on("Bank Statement Import", {
	onload(frm) {
		imf_bsi_quiet_mapping(frm);
	},
	refresh(frm) {
		// (Start Import ours: ERPNext's primary action calls frm.events.start_import when clicked)
		frm.events.start_import = imf_bsi_start_import;
		imf_bsi_quiet_mapping(frm);
		window.auto_trust?.align_label_column?.(frm);
		imf_bsi_file_name(frm);
		imf_bsi_watch_preview(frm);
		imf_bsi_bank_preview(frm);
		imf_bsi_upload_card(frm);
	},
	import_file(frm) {
		imf_bsi_file_name(frm);
		imf_bsi_bank_preview(frm);
		imf_bsi_upload_card(frm);
	},
	bank_account(frm) {
		imf_bsi_upload_card(frm);
	},
	// (ERPNext also shows them on refresh from the saved template warnings, by trigger: after it, the same cleaning)
	show_import_warnings(frm) {
		imf_bsi_hide_mapped(frm);
	},
});

function imf_bsi_file_name(frm) {
	setTimeout(() => {
		const url = frm.doc.import_file;
		const link = frm.fields_dict.import_file?.$wrapper.find(".attached-file-link");
		// (a bank's own file read into a table, "<its name>-read.csv": shown by the name it was uploaded as)
		if (url && link?.length) link.text(decodeURIComponent(url.split("/").pop()).replace(/-read(\.csv)$/i, "$1")).attr("title", url);
	}, 0);
}

function imf_bsi_watch_preview(frm) {
	const wrapper = frm.get_field("import_preview")?.$wrapper?.get(0);
	if (!wrapper || wrapper.imf_observer) return;
	// (re-rendered, the preview puts its Show Warnings button back: hidden again while there is no warning to show)
	const fit = frappe.utils.debounce(() => {
		imf_bsi_render_bank_preview(frm);
		imf_bsi_fit_preview(frm);
		imf_bsi_hide_mapped(frm);
	}, 80);
	wrapper.imf_observer = new MutationObserver(fit);
	wrapper.imf_observer.observe(wrapper, { childList: true, subtree: true });
	fit();
	// (again once the web font is in: measured in the fallback one, the headers come out narrow)
	document.fonts?.ready.then(fit);
}

function imf_bsi_fit_preview(frm) {
	const datatable = frm.import_preview?.datatable;
	if (!datatable?.wrapper?.offsetParent) return;
	// (the Bank Account column: ERPNext's need, the import's own account on every line, not shown)
	const account = datatable.getColumns().findIndex((column) => column.id === "bank_account");
	if (account >= 0) datatable.removeColumn(account);
	// (a date's header without the format ERPNext adds to it, "Tanggal (dd-mm-yyyy)": its width for the others)
	datatable.wrapper.querySelectorAll(".dt-row-header .dt-cell__content .indicator").forEach((label) => {
		const text = label.textContent.trim();
		const plain = text.replace(/\s*\([dmy/.-]+\)\s*$/i, "");
		if (plain !== text) label.textContent = plain;
	});
	// (a cell's need: its text on one line plus its padding; a header's also its mapped dot before the text. Not its
	// scroll width: never under the column's width now, it would keep a column as wide as it once was)
	const need_of = (el) => {
		const probe = document.createElement("span");
		probe.style.cssText = "position: absolute; visibility: hidden; white-space: nowrap;";
		// (the text shown: not the header's hidden column menu)
		const shown = el.cloneNode(true);
		shown.querySelectorAll(".dt-dropdown, .dt-dropdown__list, .dropdown-menu").forEach((menu) => menu.remove());
		probe.textContent = shown.textContent.replace(/\s+/g, " ").trim();
		el.appendChild(probe);
		const style = getComputedStyle(el);
		let width = probe.getBoundingClientRect().width + parseFloat(style.paddingLeft || 0) + parseFloat(style.paddingRight || 0);
		probe.remove();
		// (the mapped dot: drawn before the header's text, by the span holding it)
		if (el.querySelector(".indicator")) width += 16;
		return width;
	};
	const widest = (selector) => Math.max(0, ...[...datatable.wrapper.querySelectorAll(selector)].map(need_of));
	const columns = datatable.getColumns();
	const shown = columns.map((column, index) => (["_rowIndex", "_checkbox"].includes(column.id) ? null : index)).filter((index) => index !== null);
	// each column's need on one line (+ its 1px borders, the cell being border-box, and 2px to spare)
	const need = {};
	for (const index of shown) {
		need[index] = Math.ceil(Math.max(widest(`.dt-cell__content--col-${index}`), widest(`.dt-cell__content--header-${index}`))) + 4;
	}
	let description = columns.findIndex((column) => column.id === "description");
	if (description < 0) description = shown[shown.length - 1];
	const box = (datatable.wrapper.querySelector(".dt-scrollable")?.clientWidth || datatable.wrapper.clientWidth) - 8;
	const others = shown.filter((index) => index !== description).reduce((sum, index) => sum + need[index] + 1, 0);
	// on one line when the box holds it all (the description taking the rest); else the description on as many lines
	// as its width left needs (every row as tall as the tallest: the rows are drawn at one height)
	const wrap = others + need[description] + 1 > box;
	const width = { ...need, [description]: wrap ? Math.max(200, box - others - 1) : box - others - 1 };
	for (const index of shown) {
		// (set to it, not only widened: a column taken out shifts the others' places, and their widths with them)
		if (Math.abs(width[index] - (columns[index].width || 0)) < 1) continue;
		columns[index].width = width[index];
		datatable.columnmanager.setColumnWidth(index, width[index]);
		datatable.columnmanager.setColumnHeaderWidth(index);
	}
	datatable.style.setStyle(`.dt-cell__content--col-${description}`, wrap
		? { whiteSpace: "normal", overflowWrap: "anywhere", textOverflow: "clip", height: "auto", lineHeight: "20px" }
		: { whiteSpace: "nowrap", overflowWrap: "normal", textOverflow: "ellipsis", height: "", lineHeight: "" });
	let height = 35;
	if (wrap) {
		const cells = [...datatable.wrapper.querySelectorAll(`.dt-row:not(.dt-row-header) .dt-cell__content--col-${description}`)];
		height = Math.max(35, ...cells.map((cell) => cell.scrollHeight + 2));
	}
	if (datatable.options.cellHeight !== height) {
		datatable.options.cellHeight = height;
		datatable.style.setCellHeight();
		// (the header row keeps one line)
		datatable.style.setStyle(".dt-row-header .dt-cell", { height: "35px" });
		datatable.bodyRenderer.renderRows(datatable.bodyRenderer.getRowsToRender());
	}
	// (the body's box was sized to the rows as first drawn: again to the rows as they are now)
	datatable.style?.setBodyStyle?.();
}

// a column mapped as it should be: ERPNext's info line for it, not a warning
const imf_bsi_mapped = (warning) => warning?.type === "info" && /^Mapping column /.test(frappe.utils.html2text(warning.message || ""));

function imf_bsi_quiet_mapping(frm) {
	if (frm._imf_quiet_mapping || !frm.events.show_import_preview || !frm.events.show_import_warnings) return;
	frm._imf_quiet_mapping = true;
	const clean = (preview_data) => {
		if (preview_data?.warnings) preview_data.warnings = preview_data.warnings.filter((warning) => !imf_bsi_mapped(warning));
		return preview_data;
	};
	const show_preview = frm.events.show_import_preview;
	const show_warnings = frm.events.show_import_warnings;
	frm.events.show_import_preview = function (form, preview_data) {
		return show_preview.call(this, form, clean(preview_data));
	};
	frm.events.show_import_warnings = function (form, preview_data) {
		const saved = form.doc.template_warnings;
		form.doc.template_warnings = JSON.stringify(JSON.parse(saved || "[]").filter((warning) => !imf_bsi_mapped(warning)));
		try {
			return show_warnings.call(this, form, clean(preview_data));
		} finally {
			form.doc.template_warnings = saved;
			imf_bsi_hide_mapped(form);
		}
	};
}

// the Errors and Warnings section without the mapped columns' lines; none left, the section and the preview's Show
// Warnings button hidden
function imf_bsi_hide_mapped(frm) {
	const $warnings = frm.get_field("import_warnings")?.$wrapper;
	if (!$warnings) return;
	$warnings.find(".warning").each((_, el) => {
		if (/^Mapping column /.test(el.textContent.trim())) el.remove();
	});
	if (!$warnings.find(".warning").length) {
		$warnings.html("");
		frm.toggle_display("import_warnings_section", false);
		frm.get_field("import_preview")?.$wrapper.find("[data-action='show_warnings']").remove();
	}
}


// a bank's own file, its lines as they will be imported (bank_statement.bank_file_preview), in place of ERPNext's
// preview of the table it was read into
function imf_bsi_bank_preview(frm) {
	const read = !frm.is_new() && /-read\.csv$/i.test(frm.doc.import_file || "");
	const key = read ? `${frm.doc.name}|${frm.doc.import_file}` : null;
	if (!key) {
		frm._imf_bank_preview = null;
		return imf_bsi_render_bank_preview(frm);
	}
	if (frm._imf_bank_preview?.key === key) return imf_bsi_render_bank_preview(frm);
	frm._imf_bank_preview = { key, data: null };
	frappe.xcall("imogi_finance.bank_statement.bank_file_preview", { name: frm.doc.name }).then((data) => {
		if (frm._imf_bank_preview?.key !== key) return;
		frm._imf_bank_preview.data = data;
		imf_bsi_render_bank_preview(frm);
	});
}

// The statement as the bank wrote it, laid out to be read down a column rather than deciphered row by
// row: a line naming the account, a strip of what the file comes to, then the transactions.
//
// The Bank Account column is gone. It repeated the same long value on every row — the account is named
// once above the table and again on the form — and the width it took was coming out of the description,
// which is the one column that actually needs it.
function imf_bsi_render_bank_preview(frm) {
	const $wrapper = frm.get_field("import_preview")?.$wrapper;
	if (!$wrapper) return;
	const data = frm._imf_bank_preview?.data;
	if (!data) {
		$wrapper.removeClass("imf-bank-preview-on").find(".imf-bank-preview").remove();
		return;
	}
	$wrapper.addClass("imf-bank-preview-on");
	imf_bsi_upload_card(frm);
	if ($wrapper.find(".imf-bank-preview").length) return;
	imf_bsi_preview_style();

	const esc = frappe.utils.escape_html;
	// (whole rupiah unless the bank's amount has sen, as interest does: the room goes to the description)
	const amount = (value) => esc(format_number(value, null, Math.round(flt(value) * 100) % 100 ? 2 : 0));
	const money = (value) => (flt(value) ? amount(value) : "");

	const totals = data.totals || {};
	const pending = data.pending || {};
	const held = flt(pending.withdrawal) + flt(pending.deposit);

	const facts = [
		data.account_no && `<span class="imf-bp-fact">${__("No. Rekening")} <b>${esc(data.account_no)}</b></span>`,
		data.holder && `<span class="imf-bp-fact">${esc(data.holder)}</span>`,
		data.period && `<span class="imf-bp-fact">${esc(data.period)}</span>`,
	].filter(Boolean);

	const tiles = [
		[__("Uang Masuk"), money(totals.deposit) || "0", "imf-bp-in"],
		[__("Uang Keluar"), money(totals.withdrawal) || "0", "imf-bp-out"],
		[__("Transaksi"), String(totals.count ?? data.rows.length), ""],
		[__("Saldo Akhir"), totals.closing == null ? "—" : amount(totals.closing), ""],
	]
		.map(
			([label, value, css]) => `<div class="imf-bp-total">
				<div class="imf-bp-total-label text-muted">${label}</div>
				<div class="imf-bp-total-value ${css}">${value}</div>
			</div>`
		)
		.join("");

	// the lines the bank has moved but not yet dated: said here, where it stays, instead of in a dialog
	// that has to be dismissed on every save
	const note = pending.count
		? `<div class="imf-bp-note">${frappe.utils.icon("es-line-alert-triangle", "sm")}<span>${__(
				"{0} baris bertanda PEND ({1}) masih diproses bank dan belum punya tanggal transaksi, jadi tidak ikut diimpor. Baris itu masuk di rekening koran berikutnya.",
				[pending.count, `<b>${amount(held)}</b>`]
		  )}</span></div>`
		: "";

	const rows = data.rows
		.map(
			(row, index) => `<tr>
			<td class="imf-bp-nowrap text-muted">${index + 1}</td>
			<td class="imf-bp-nowrap imf-bp-date">${esc(frappe.datetime.str_to_user(row.date))}</td>
			<td class="imf-bp-text">
				${row.party ? `<div class="imf-bp-party">${esc(row.party)}</div>` : ""}
				<div class="${row.party ? "imf-bp-raw" : ""}">${esc(row.description)}</div>
			</td>
			<td class="imf-bp-num imf-bp-in">${money(row.deposit)}</td>
			<td class="imf-bp-num imf-bp-out">${money(row.withdrawal)}</td>
			<td class="imf-bp-num text-muted">${amount(row.balance)}</td>
		</tr>`
		)
		.join("");

	const columns = [
		["#", ""],
		[__("Tanggal"), ""],
		[__("Keterangan"), ""],
		[__("Masuk"), "imf-bp-num"],
		[__("Keluar"), "imf-bp-num"],
		[__("Saldo"), "imf-bp-num"],
	];

	$wrapper.append(`<div class="imf-bank-preview">
		<div class="imf-bp-info"><span class="imf-bp-bank">${esc(data.bank)}</span>${facts.join("")}</div>
		<div class="imf-bp-totals">${tiles}</div>
		${note}
		<div class="imf-bp-scroll">
			<table class="imf-bp-table">
				<thead><tr>${columns.map(([label, css]) => `<th class="${css}">${esc(label)}</th>`).join("")}</tr></thead>
				<tbody>${rows}</tbody>
				<tfoot><tr>
					<td colspan="3" class="imf-bp-foot-label">${__("Total {0} transaksi", [totals.count ?? data.rows.length])}</td>
					<td class="imf-bp-num imf-bp-in">${money(totals.deposit)}</td>
					<td class="imf-bp-num imf-bp-out">${money(totals.withdrawal)}</td>
					<td></td>
				</tr></tfoot>
			</table>
		</div>
	</div>`);
}

// injected rather than added to public/css/imogi_finance.bundle.css, which is built and would want a
// `bench build` on top of the restart a JS change already needs
function imf_bsi_preview_style() {
	if (document.getElementById("imf-bp-style")) return;
	const style = document.createElement("style");
	style.id = "imf-bp-style";
	style.textContent = `
		.imf-bp-fact + .imf-bp-fact::before { content: "·"; margin-right: 18px; color: var(--text-muted); }
		.imf-bp-totals { flex-wrap: wrap; }
		.imf-bp-total { background: var(--card-bg); }
		.imf-bp-note {
			display: flex; align-items: flex-start; gap: 8px;
			padding: 10px 12px; margin-bottom: 12px;
			border: 1px solid var(--border-color); border-left: 3px solid var(--orange-500, #f59e0b);
			border-radius: var(--border-radius-md, 8px);
			background: var(--subtle-fg); font-size: var(--text-sm); color: var(--text-color);
		}
		.imf-bp-note svg { flex: none; margin: 1px 0 0; width: 14px; height: 14px; color: var(--orange-600, #d97706); }

		/* the table scrolls inside its own box, so a long statement never widens the page */
		.imf-bp-scroll { overflow-x: auto; }
		.imf-bp-table thead th { position: sticky; top: 0; z-index: 1; }
		.imf-bp-table tbody tr:nth-child(even) td { background: var(--subtle-fg); }
		.imf-bp-table tbody tr:hover td { background: var(--control-bg); }
		.imf-bp-table .imf-bp-date { color: var(--text-color); }
		.imf-bp-party { font-weight: 600; }
		/* the bank's own wording kept under the name read out of it: quieter, but never hidden */
		.imf-bp-raw { color: var(--text-muted); font-size: var(--text-sm); margin-top: 1px; }
		.imf-bp-table tfoot td {
			background: var(--at-sidebar-active-bg, var(--subtle-fg));
			font-weight: 600; border-top: 1px solid var(--border-color); border-bottom: none;
		}
		.imf-bp-foot-label { text-align: right; color: var(--text-muted); font-weight: 500; }
		/* an empty amount cell must not be painted green or red by the column's colour */
		.imf-bp-table td.imf-bp-num:empty { color: inherit !important; }
	`;
	document.head.appendChild(style);
}

// ---- the upload card ----------------------------------------------------------------------------------------------
// One card in the right column, beside Company / Bank Account, in place of ERPNext's own file controls (Import File,
// Google Sheets, MT940, delimiters, Download Template, still there under it on "Other import options"): before a
// file, what to upload and a Choose file button (a new import saved first: a file is attached to a saved one); with a
// file, the file by the name it was uploaded as, its account, period and transactions (from the bank's file),
// Replace / Remove; once imported, its result. Its upload is the hidden Import File control's own, so the file is
// read as before.
function imf_bsi_upload_card(frm) {
	const layout = frm.layout?.wrapper;
	// (the right column: the one of ERPNext's file controls)
	const column = frm.fields_dict.import_file?.$wrapper?.closest(".form-column");
	if (!layout || !column?.length) return;
	layout.toggleClass("imf-bsi-simple", !frm._imf_more_options);

	const esc = frappe.utils.escape_html;
	const url = frm.doc.import_file || frm.doc.google_sheets_url;
	const data = frm._imf_bank_preview?.data;
	const has_account = Boolean(frm.doc.bank_account);
	const imported = frm.doc.status === "Success" || frm.doc.status === "Partial Success";
	const name = frm.doc.import_file
		? decodeURIComponent(frm.doc.import_file.split("/").pop()).replace(/-read(\.csv)$/i, "$1")
		: frm.doc.google_sheets_url
			? __("Google Sheet")
			: "";
	const info = Object.fromEntries((data?.info || []).map(([key, value]) => [key.toLowerCase(), value]));
	const facts = data
		? [
				[__("Account"), info["no. rekening"]],
				[__("Period"), info["periode"]],
				[__("Transactions"), String(data.rows?.length ?? "")],
		  ].filter(([, value]) => value)
		: [];
	const fact_html = facts
		.map(([label, value]) => `<span class="imf-bsi-fact"><span class="imf-bsi-fact-label">${esc(label)}</span>${esc(value)}</span>`)
		.join("");

	let body;
	if (!url) {
		body = `
			<div class="imf-bsi-icon">${frappe.utils.icon("es-line-file-upload", "md")}</div>
			<div class="imf-bsi-text">
				<div class="imf-bsi-title">${__("Upload a bank statement")}</div>
				<div class="imf-bsi-desc">${
					has_account
						? __("The CSV from KlikBCA Bisnis or PermataNet, as you downloaded it (file name unchanged). It must be the statement of {0}.", [`<b>${esc(frm.doc.bank_account)}</b>`])
						: __("Choose the bank account first.")
				}</div>
			</div>
			<div class="imf-bsi-actions">
				<button class="btn btn-primary btn-sm imf-bsi-choose"${has_account ? "" : " disabled"}>${__("Choose file")}</button>
			</div>`;
	} else {
		const status = frm._imf_importing
			? `<span class="imf-bsi-status imf-bsi-status-busy">${__("Importing…")}</span>`
			: imported
			? `<span class="imf-bsi-status imf-bsi-status-done">${__("Imported")}</span>`
			: frm.doc.status === "Error"
				? `<span class="imf-bsi-status imf-bsi-status-error">${__("Import failed")}</span>`
				: "";
		body = `
			<div class="imf-bsi-icon${imported ? " imf-bsi-icon-done" : ""}">${frappe.utils.icon(imported ? "es-line-check" : "es-line-filetype", "md")}</div>
			<div class="imf-bsi-text">
				<div class="imf-bsi-title"><span class="imf-bsi-name" title="${esc(url)}">${esc(name)}</span>${status}</div>
				${fact_html ? `<div class="imf-bsi-facts">${fact_html}</div>` : imported ? "" : `<div class="imf-bsi-desc">${__("Check the preview below, then Start Import.")}</div>`}
			</div>
			<div class="imf-bsi-actions">${
				imported || frm.doc.google_sheets_url || frm._imf_importing
					? ""
					: `<button class="btn btn-default btn-sm imf-bsi-choose">${__("Replace")}</button>
					   <button class="btn btn-link btn-sm imf-bsi-remove">${__("Remove")}</button>`
			}</div>`;
	}

	const $card = $(`
		<div class="imf-bsi-upload-section">
			<div class="imf-bsi-upload${url ? " imf-bsi-has-file" : ""}">${body}</div>
			${imported ? "" : `<button class="btn btn-link btn-xs imf-bsi-more">${frm._imf_more_options ? __("Hide other import options") : __("Other import options")}</button>`}
		</div>
	`);
	$card.find(".imf-bsi-choose").on("click", () => imf_bsi_choose_file(frm));
	// (the Import File control's own Clear: asked, the attachment removed, saved)
	$card.find(".imf-bsi-remove").on("click", () => frm.fields_dict.import_file?.clear_attachment?.());
	$card.find(".imf-bsi-more").on("click", () => {
		frm._imf_more_options = !frm._imf_more_options;
		imf_bsi_upload_card(frm);
		// (the label column measured again: the options' labels, Import MT940 Format, hidden until now)
		window.auto_trust?.align_label_column?.(frm);
	});
	layout.find(".imf-bsi-upload-section").remove();
	column.prepend($card);
}

// Start Import: ERPNext's own (its background job), shown at once (the button locked, the card "Importing…") and
// followed by the import's status itself, every 1.5 s: the form reloads when it is done even when the browser misses
// ERPNext's realtime refresh (a click otherwise looked unanswered, and was clicked again)
function imf_bsi_start_import(frm) {
	if (frm._imf_importing) return;
	const done = () => {
		clearInterval(frm._imf_import_poll);
		frm._imf_importing = false;
	};
	frm._imf_importing = true;
	frm.page.set_indicator(__("Importing…"), "orange");
	frm.page.btn_primary?.prop("disabled", true);
	imf_bsi_upload_card(frm);
	frappe
		.xcall("erpnext.accounts.doctype.bank_statement_import.bank_statement_import.form_start_import", { data_import: frm.doc.name })
		.then(() => {
			frm.disable_save();
			const started = Date.now();
			frm._imf_import_poll = setInterval(async () => {
				const { status } = (await frappe.db.get_value("Bank Statement Import", frm.doc.name, "status"))?.message || {};
				if (status && status !== "Pending") {
					done();
					frm.reload_doc();
				} else if (Date.now() - started > 5 * 60 * 1000) {
					done();
					frm.reload_doc();
					frappe.msgprint(__("The import is still running in the background. Open this import again in a few minutes to see its result."));
				}
			}, 1500);
		})
		.catch(() => {
			done();
			frm.page.btn_primary?.prop("disabled", false);
			frm.refresh();
		});
}

// the hidden Import File control's own upload (a new or changed import saved first: a file goes on a saved one)
async function imf_bsi_choose_file(frm) {
	if (!frm.doc.bank_account) return;
	if (frm.is_new() || frm.is_dirty()) await frm.save();
	frm.fields_dict.import_file?.on_attach_click?.();
}
