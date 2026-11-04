// Copyright (c) 2026, Imogi and contributors
//
// One page for every bulk upload there is: the product/recipe/price sheet and the stock
// opname sheet. They were two separate errands with the same shape -- pick a file, check it,
// then write it -- and keeping them apart meant two shortcuts to remember and two places to
// look when an upload went wrong.

frappe.provide("imogi_finance");

frappe.pages["imogi-data-import"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Import Data"),
		single_column: true,
	});

	new imogi_finance.ImportHub(page);
};

imogi_finance.ImportHub = class ImportHub {
	constructor(page) {
		this.page = page;
		this.tabs = [
			{
				key: "opname",
				label: __("Opening Stock & Opname"),
				hint: __(
					"Satu sheet hitung fisik per cabang. Pilih Opening Stock untuk saldo awal, atau Stock Opname untuk koreksi stok."
				),
				build: ($parent) => new imogi_finance.StockOpname(this.page, $parent),
			},
			{
				key: "produk",
				label: __("Produk & Resep"),
				hint: __("Sheet mapping jadi Item, BOM dan Item Price."),
				build: ($parent) => new imogi_finance.ProductImport(this.page, $parent),
				// product_import is System Manager only on the server. Showing the tab to a stock
				// user anyway would just hand them a button that answers with a permission error.
				roles: ["System Manager"],
			},
		].filter((tab) => !tab.roles || tab.roles.some((role) => frappe.user.has_role(role)));
		this.built = {};
		this.make();
	}

	make() {
		this.$body = $(`
			<div class="imf-hub">
				<div class="imf-hub-tabs"></div>
				<div class="imf-hub-hint text-muted"></div>
				<div class="imf-hub-panes"></div>
			</div>
		`).appendTo(this.page.main);

		this.inject_style();

		const $tabs = this.$body.find(".imf-hub-tabs");
		const $panes = this.$body.find(".imf-hub-panes");
		this.tabs.forEach((tab) => {
			$(`<button class="imf-hub-tab" data-tab="${tab.key}">${tab.label}</button>`).appendTo($tabs);
			$(`<div class="imf-hub-pane" data-tab="${tab.key}"></div>`).appendTo($panes);
		});

		$tabs.on("click", ".imf-hub-tab", (event) => this.show($(event.currentTarget).data("tab")));
		this.show(this.tabs[0].key);
	}

	show(key) {
		const tab = this.tabs.find((candidate) => candidate.key === key);
		if (!tab) return;

		this.$body.find(".imf-hub-tab").removeClass("active");
		this.$body.find(`.imf-hub-tab[data-tab="${key}"]`).addClass("active");
		this.$body.find(".imf-hub-pane").hide();
		const $pane = this.$body.find(`.imf-hub-pane[data-tab="${key}"]`).show();
		this.$body.find(".imf-hub-hint").text(tab.hint);

		// built on first view: the product importer alone is a page's worth of controls, and
		// building both up front would make the tab that is never opened cost the one that is
		if (!this.built[key]) {
			this.built[key] = tab.build($pane);
		}
	}

	inject_style() {
		if (document.getElementById("imf-hub-style")) return;
		const style = document.createElement("style");
		style.id = "imf-hub-style";
		style.textContent = `
			.imf-hub-tabs { display: flex; gap: 4px; border-bottom: 1px solid var(--border-color); }
			.imf-hub-tab {
				border: 0; background: none; padding: 8px 14px; font-size: 13px; font-weight: 500;
				color: var(--text-muted); border-bottom: 2px solid transparent; margin-bottom: -1px;
				cursor: pointer;
			}
			.imf-hub-tab:hover { color: var(--text-color); }
			.imf-hub-tab.active { color: var(--text-color); border-bottom-color: var(--primary); font-weight: 600; }
			.imf-hub-hint { font-size: 12px; padding: 10px 0 2px; }

			.imf-pi { padding: 0 0 40px; }
			.imf-pi-actions { display: flex; gap: 8px; margin: 16px 0; }
			.imf-pi-cards { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 16px; }
			.imf-pi-card {
				flex: 1 1 130px; padding: 12px 14px; background: var(--fg-color);
				border: 1px solid var(--border-color); border-radius: var(--border-radius-md, 8px);
			}
			.imf-pi-card .num { font-size: 22px; font-weight: 700; }
			.imf-pi-card .lbl { font-size: 11px; color: var(--text-muted); text-transform: uppercase; letter-spacing: .5px; }
			.imf-pi-section { margin-bottom: 14px; }
			.imf-pi-section h5 { font-size: 13px; font-weight: 600; margin-bottom: 6px; }
			.imf-pi-warn { color: var(--text-on-light-orange, #9a6700); font-size: 12px; padding: 3px 0; }
			.imf-pi-err { color: var(--text-on-light-red, #b03030); font-size: 12px; padding: 3px 0; }
			.imf-pi-banner {
				padding: 10px 14px; border-radius: var(--border-radius-md, 8px);
				margin-bottom: 14px; font-size: 13px; font-weight: 600;
			}
			.imf-pi-banner.dry { background: var(--control-bg); color: var(--text-color); }
			.imf-pi-banner.done { background: var(--bg-green, #e6f4ea); color: var(--text-on-green, #1a7f37); }

			.imf-op-table { width: 100%; font-size: 12px; border-collapse: collapse; }
			.imf-op-table th {
				text-align: left; font-size: 11px; text-transform: uppercase; letter-spacing: .4px;
				color: var(--text-muted); font-weight: 600; padding: 6px 8px;
				border-bottom: 1px solid var(--border-color); position: sticky; top: 0;
				background: var(--fg-color);
			}
			.imf-op-table td { padding: 5px 8px; border-bottom: 1px solid var(--border-color); }
			.imf-op-table td.num { text-align: right; font-variant-numeric: tabular-nums; }
			.imf-op-scroll {
				max-height: 460px; overflow: auto; border: 1px solid var(--border-color);
				border-radius: var(--border-radius-md, 8px); background: var(--fg-color);
			}
			.imf-op-up { color: var(--text-on-green, #1a7f37); font-weight: 600; }
			.imf-op-down { color: var(--text-on-light-red, #b03030); font-weight: 600; }
			.imf-op-code { color: var(--text-muted); font-size: 11px; }
		`;
		document.head.appendChild(style);
	}
};

// ---------------------------------------------------------------------------- opname
//
// Branch first, because that is the question the person doing the count actually has
// ("opname cabang mana"). The warehouse behind it is filled in from the POS Profile and
// left editable -- a branch that does not sell through POS has no profile to read, and a
// field that silently stays empty is worse than one you can set.
imogi_finance.StockOpname = class StockOpname {
	constructor(page, $parent) {
		this.page = page;
		this.$parent = $parent || page.main;
		this.make();
	}

	make() {
		this.$body = $(`
			<div class="imf-pi">
				<div class="imf-op-form"></div>
				<div class="imf-pi-actions">
					<button class="btn btn-default imf-op-preview">${__("Cek Dulu")}</button>
					<button class="btn btn-primary imf-op-run">${__("Buat Stock Opname")}</button>
				</div>
				<div class="imf-op-result"></div>
			</div>
		`).appendTo(this.$parent);

		this.make_form();
		this.$body.find(".imf-op-preview").on("click", () => this.run(1));
		this.$body.find(".imf-op-run").on("click", () => this.confirm_then_run());
	}

	make_form() {
		const me = this;
		this.form = new frappe.ui.FieldGroup({
			parent: this.$body.find(".imf-op-form"),
			fields: [
				{
					fieldname: "purpose",
					label: __("Jenis"),
					fieldtype: "Select",
					reqd: 1,
					// the values are ERPNext's own Purpose strings and must stay exact
					options: [
						{ label: __("Opening Stock — saldo awal"), value: "Opening Stock" },
						{ label: __("Stock Opname — koreksi stok"), value: "Stock Reconciliation" },
					],
					default: "Stock Reconciliation",
					onchange: () => me.purpose_changed(),
					description: __("Dokumennya sama; yang membedakan hanya ini dan akun selisihnya."),
				},
				{ fieldtype: "Column Break" },
				{ fieldtype: "Section Break" },
				{
					fieldname: "branch",
					label: __("Cabang"),
					fieldtype: "Link",
					options: "Branch",
					onchange: () => me.branch_changed(),
					description: __("Gudangnya diisi otomatis dari POS Profile cabang ini."),
				},
				{ fieldtype: "Column Break" },
				{
					fieldname: "warehouse",
					label: __("Gudang"),
					fieldtype: "Link",
					options: "Warehouse",
					reqd: 1,
					get_query: () => ({ filters: { is_group: 0 } }),
				},
				{ fieldtype: "Section Break" },
				{
					fieldname: "posting_date",
					label: __("Tanggal Hitung"),
					fieldtype: "Date",
					default: frappe.datetime.get_today(),
					reqd: 1,
					description: __("Waktu stok dihitung di lapangan, bukan waktu file diupload."),
				},
				{ fieldtype: "Column Break" },
				{
					fieldname: "posting_time",
					label: __("Jam Hitung"),
					fieldtype: "Time",
					default: frappe.datetime.now_time(),
					reqd: 1,
				},
				{ fieldtype: "Section Break" },
				{
					fieldname: "file_url",
					label: __("File Opname (.xlsx / .csv)"),
					fieldtype: "Attach",
					reqd: 1,
					description: __("Kolom: NAMA PRODUK, JUMLAH, SATUAN, KETERANGAN."),
				},
				{ fieldtype: "Section Break" },
				{
					fieldname: "expense_account",
					label: __("Akun Selisih"),
					fieldtype: "Link",
					options: "Account",
					get_query: () => {
						const filters = { is_group: 0, company: me.form.get_value("company") };
						// an opening balance has no earlier valuation to be a gain or loss against,
						// so ERPNext takes only a Balance Sheet account here -- filter rather than
						// let the pick fail at submit
						if (me.form.get_value("purpose") === "Opening Stock") {
							filters.report_type = "Balance Sheet";
						}
						return { filters };
					},
					description: __(
						"Kosongkan untuk pakai Stock Adjustment perusahaan. Untuk Opening Stock — dan untuk entri stok PERTAMA di database — ERPNext minta akun Neraca."
					),
				},
				{ fieldtype: "Column Break" },
				{
					fieldname: "cost_center",
					label: __("Cost Center"),
					fieldtype: "Link",
					options: "Cost Center",
					get_query: () => ({ filters: { is_group: 0 } }),
					description: __("Diisi dari POS Profile cabang. Dipakai waktu submit."),
				},
				{
					fieldname: "company",
					label: __("Company"),
					fieldtype: "Link",
					options: "Company",
					default: frappe.defaults.get_default("company"),
					hidden: 1,
				},
				{ fieldtype: "Section Break" },
				{
					fieldname: "blank_qty",
					label: __("Baris tanpa angka"),
					fieldtype: "Select",
					options: [
						{ label: __("Lewati"), value: "skip" },
						{ label: __("Anggap 0 (stok dikosongkan)"), value: "zero" },
					],
					default: "skip",
					description: __("Tanda '-' di kolom JUMLAH: dianggap belum dihitung, atau dihitung nol."),
				},
				{ fieldtype: "Column Break" },
				{
					fieldname: "ignore_uom",
					label: __("Abaikan beda satuan"),
					fieldtype: "Check",
					default: 0,
					description: __("Kalau mati, baris yang satuannya beda dari satuan stok ditolak."),
				},
				{
					fieldname: "submit_doc",
					label: __("Langsung submit"),
					fieldtype: "Check",
					default: 0,
					description: __("Kalau mati, hasilnya draft dulu supaya bisa diperiksa."),
				},
			],
		});
		this.form.make();
		this.apply_defaults();
	}

	apply_defaults() {
		frappe.call({ method: "imogi_finance.stock_opname.form_defaults" }).then((response) => {
			const found = (response && response.message) || {};
			// a database with nothing in its stock ledger is being opened, not recounted
			if (found.purpose) this.form.set_value("purpose", found.purpose);
			if (found.expense_account) this.form.set_value("expense_account", found.expense_account);
			this.purpose_changed();
		});
	}

	purpose_changed() {
		const opening = this.form.get_value("purpose") === "Opening Stock";
		this.$body
			.find(".imf-op-run")
			.text(opening ? __("Buat Opening Stock") : __("Buat Stock Opname"));
	}

	branch_changed() {
		const branch = this.form.get_value("branch");
		if (!branch) return;
		frappe
			.call({ method: "imogi_finance.stock_opname.warehouse_for_branch", args: { branch } })
			.then((response) => {
				const found = (response && response.message) || {};
				if (found.warehouse) {
					this.form.set_value("warehouse", found.warehouse);
					if (found.company) this.form.set_value("company", found.company);
					if (found.cost_center) this.form.set_value("cost_center", found.cost_center);
					if (found.expense_account && !this.form.get_value("expense_account")) {
						this.form.set_value("expense_account", found.expense_account);
					}
				} else {
					// said out loud: an empty warehouse field after picking a branch looks broken
					frappe.show_alert({
						message: __("Cabang {0} belum punya POS Profile — pilih gudangnya manual.", [branch]),
						indicator: "orange",
					});
				}
			});
	}

	args(dry_run) {
		const values = this.form.get_values();
		if (!values) return null;
		return {
			file_url: values.file_url,
			warehouse: values.warehouse,
			purpose: values.purpose || "Stock Reconciliation",
			posting_date: values.posting_date,
			posting_time: values.posting_time,
			company: values.company,
			expense_account: values.expense_account,
			cost_center: values.cost_center,
			blank_qty: values.blank_qty || "skip",
			ignore_uom: values.ignore_uom ? 1 : 0,
			submit: dry_run ? 0 : values.submit_doc ? 1 : 0,
		};
	}

	confirm_then_run() {
		const values = this.form.get_values();
		if (!values) return;
		const submitting = !!values.submit_doc;
		const kind = values.purpose === "Opening Stock" ? __("Opening Stock") : __("Stock Opname");
		frappe.confirm(
			submitting
				? __("{0} akan dibuat DAN langsung disubmit — stok dan jurnal ikut berubah. Lanjut?", [kind])
				: __("Buat {0} (draft) dari file ini?", [kind]),
			() => this.run(0)
		);
	}

	run(dry_run) {
		const args = this.args(dry_run);
		if (!args) return;
		if (!args.file_url) {
			frappe.msgprint(__("Upload file opname dulu."));
			return;
		}

		frappe
			.call({
				method: dry_run
					? "imogi_finance.stock_opname.preview"
					: "imogi_finance.stock_opname.run_opname",
				args,
				freeze: true,
				freeze_message: dry_run ? __("Mengecek...") : __("Membuat Stock Opname..."),
			})
			.then((response) => {
				if (response && response.message) this.render(response.message);
			});
	}

	render(report) {
		const $out = this.$body.find(".imf-op-result").empty();
		const escape = frappe.utils.escape_html;

		if (report.dry_run) {
			$out.append(
				`<div class="imf-pi-banner dry">${
					report.message
						? escape(report.message)
						: __("Belum ada yang disimpan. Ini rencananya.")
				}</div>`
			);
			// the account is checked here too, so it is seen while the form is still open
			// instead of at the moment the document is written
			if (report.account_note) {
				$out.append(
					`<div class="imf-pi-section"><div class="imf-pi-err">✕ ${report.account_note}</div></div>`
				);
			}
		} else {
			const link = `/app/stock-reconciliation/${encodeURIComponent(report.stock_reconciliation)}`;
			$out.append(
				`<div class="imf-pi-banner done">${__("Stock Opname dibuat")}:
					<a href="${link}">${escape(report.stock_reconciliation)}</a>
					${report.docstatus === 1 ? __("(submitted)") : __("(draft — periksa lalu submit)")}
				</div>`
			);
		}

		const summary = report.summary || {};
		const cards = [
			[__("Baris di sheet"), summary.rows],
			[__("Disesuaikan"), summary.to_import],
			[__("Stok naik"), summary.naik],
			[__("Stok turun"), summary.turun],
			[__("Dilewati"), summary.skipped],
			[__("Ditolak"), summary.blocked],
		];
		$out.append(
			`<div class="imf-pi-cards">${cards
				.map(
					([label, value]) =>
						`<div class="imf-pi-card"><div class="num">${
							value === undefined ? "—" : value
						}</div><div class="lbl">${label}</div></div>`
				)
				.join("")}</div>`
		);

		const lines = report.lines || [];
		if (lines.length) {
			const body = lines
				.map((line) => {
					const difference = flt(line.difference);
					const klass = difference > 0 ? "imf-op-up" : "imf-op-down";
					const sign = difference > 0 ? "+" : "";
					return `<tr>
						<td class="num">${line.row_no}</td>
						<td>${escape(line.item_name || "")}<div class="imf-op-code">${escape(line.item_code)}</div></td>
						<td>${escape(line.stock_uom || "")}</td>
						<td class="num">${format_number(line.current_qty)}</td>
						<td class="num">${format_number(line.qty)}</td>
						<td class="num ${klass}">${sign}${format_number(difference)}</td>
						<td>${escape(line.warning || line.note || "")}</td>
					</tr>`;
				})
				.join("");
			$out.append(`
				<div class="imf-pi-section">
					<h5>${__("Baris yang disesuaikan")}</h5>
					<div class="imf-op-scroll"><table class="imf-op-table">
						<thead><tr>
							<th>${__("Baris")}</th><th>${__("Item")}</th><th>${__("Satuan")}</th>
							<th class="num">${__("Sistem")}</th><th class="num">${__("Hitung")}</th>
							<th class="num">${__("Selisih")}</th><th>${__("Catatan")}</th>
						</tr></thead>
						<tbody>${body}</tbody>
					</table></div>
				</div>
			`);
		}

		const problems = [
			["blocked", __("Ditolak — tidak ikut diimport"), "imf-pi-err", "✕"],
			["skipped", __("Dilewati"), "imf-pi-warn", "⚠"],
		];
		problems.forEach(([key, label, klass, mark]) => {
			const bucket = report[key] || [];
			if (!bucket.length) return;
			const body = bucket
				.map(
					(row) =>
						`<div class="${klass}">${mark} ${__("Baris")} ${row.row_no} — ${escape(
							row.name || ""
						)}: ${escape(row.problem || "")}</div>`
				)
				.join("");
			$out.append(`<div class="imf-pi-section"><h5>${label} (${bucket.length})</h5>${body}</div>`);
		});
	}
};

// --------------------------------------------------------------------------- produk
//
// Unchanged from the page it used to have to itself, except that it now renders into a tab
// it is handed rather than into the page body.
imogi_finance.ProductImport = class ProductImport {
	constructor(page, $parent) {
		this.page = page;
		this.$parent = $parent || page.main;
		this.csv_text = null;
		this.csv_name = null;
		this.make();
	}

	make() {
		this.$body = $(`
			<div class="imf-pi">
				<div class="imf-pi-drop">
					<div class="imf-pi-drop-title">${__("Pilih file CSV mapping")}</div>
					<div class="imf-pi-drop-hint">${__(
						"Baris produk (punya Harga Jual) diikuti baris komponen BBK-xxx."
					)}</div>
					<input type="file" accept=".csv,text/csv" class="imf-pi-file" />
					<div class="imf-pi-fileinfo text-muted"></div>
				</div>
				<div class="imf-pi-options"></div>
				<div class="imf-pi-actions">
					<button class="btn btn-default imf-pi-dry">${__("Cek Dulu (Dry Run)")}</button>
					<button class="btn btn-primary imf-pi-run">${__("Import Sekarang")}</button>
				</div>
				<div class="imf-pi-danger">
					<div class="imf-pi-danger-title">${__("Bersihkan katalog")}</div>
					<div class="imf-pi-danger-hint">${__(
						"Hapus SEMUA Item, BOM dan Item Price supaya sheet bisa diimport dari nol. Hanya untuk site uji — transaksi yang memakai item akan ikut bermasalah."
					)}</div>
					<button class="btn btn-default btn-sm imf-pi-purge-check">${__("Lihat jumlahnya")}</button>
					<button class="btn btn-danger btn-sm imf-pi-purge">${__("Hapus Semua")}</button>
				</div>
				<div class="imf-pi-result"></div>
			</div>
		`).appendTo(this.$parent);

		this.inject_style();
		this.make_options();
		this.bind();
	}

	inject_style() {
		if (document.getElementById("imf-pi-style")) return;
		const style = document.createElement("style");
		style.id = "imf-pi-style";
		style.textContent = `
			.imf-pi { padding: 0 0 40px; }
			.imf-pi-drop {
				border: 1px dashed var(--border-color); border-radius: var(--border-radius-md, 8px);
				padding: 20px; background: var(--fg-color); margin-bottom: 16px;
			}
			.imf-pi-drop-title { font-weight: 600; margin-bottom: 4px; }
			.imf-pi-drop-hint { color: var(--text-muted); font-size: 12px; margin-bottom: 12px; }
			.imf-pi-fileinfo { font-size: 12px; margin-top: 8px; }
			.imf-pi-actions { display: flex; gap: 8px; margin: 16px 0; }
			.imf-pi-cards { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 16px; }
			.imf-pi-card {
				flex: 1 1 130px; padding: 12px 14px; background: var(--fg-color);
				border: 1px solid var(--border-color); border-radius: var(--border-radius-md, 8px);
			}
			.imf-pi-card .num { font-size: 22px; font-weight: 700; }
			.imf-pi-card .lbl { font-size: 11px; color: var(--text-muted); text-transform: uppercase; letter-spacing: .5px; }
			.imf-pi-section { margin-bottom: 14px; }
			.imf-pi-section h5 { font-size: 13px; font-weight: 600; margin-bottom: 6px; }
			.imf-pi-line { font-size: 12px; padding: 3px 0; border-bottom: 1px solid var(--border-color); }
			.imf-pi-line:last-child { border-bottom: 0; }
			.imf-pi-line .k { font-weight: 600; }
			.imf-pi-codes { color: var(--text-muted); word-break: break-word; }
			.imf-pi-warn { color: var(--text-on-light-orange, #9a6700); font-size: 12px; padding: 3px 0; }
			.imf-pi-err { color: var(--text-on-light-red, #b03030); font-size: 12px; padding: 3px 0; }
			.imf-pi-banner {
				padding: 10px 14px; border-radius: var(--border-radius-md, 8px);
				margin-bottom: 14px; font-size: 13px; font-weight: 600;
			}
			.imf-pi-banner.dry { background: var(--control-bg); color: var(--text-color); }
			.imf-pi-banner.done { background: var(--bg-green, #e6f4ea); color: var(--text-on-green, #1a7f37); }
			.imf-pi-danger {
				margin-top: 24px; padding: 14px 16px;
				border: 1px solid var(--border-color); border-left: 3px solid var(--text-on-light-red, #b03030);
				border-radius: var(--border-radius-md, 8px); background: var(--fg-color);
			}
			.imf-pi-danger-title { font-weight: 600; font-size: 13px; margin-bottom: 4px; }
			.imf-pi-danger-hint { color: var(--text-muted); font-size: 12px; margin-bottom: 10px; }
			.imf-pi-danger .btn { margin-right: 6px; }
		`;
		document.head.appendChild(style);
	}

	make_options() {
		this.options = new frappe.ui.FieldGroup({
			parent: this.$body.find(".imf-pi-options"),
			fields: [
				{
					fieldname: "company",
					label: __("Company"),
					fieldtype: "Link",
					options: "Company",
					default: frappe.defaults.get_default("company"),
					reqd: 1,
				},
				{ fieldtype: "Column Break" },
				{
					fieldname: "selling_price_list",
					label: __("Price List (Jual)"),
					fieldtype: "Link",
					options: "Price List",
					default: "Standard Selling",
					reqd: 1,
				},
				{ fieldtype: "Section Break" },
				{
					fieldname: "raw_material_group",
					label: __("Item Group Bahan Baku"),
					fieldtype: "Link",
					options: "Item Group",
					default: "Raw Material",
					reqd: 1,
				},
				{ fieldtype: "Column Break" },
				{
					fieldname: "product_group",
					label: __("Item Group Produk"),
					fieldtype: "Link",
					options: "Item Group",
					default: "Products",
					reqd: 1,
				},
				{ fieldtype: "Section Break" },
				{
					fieldname: "products_maintain_stock",
					label: __("Produk jadi item stok"),
					fieldtype: "Check",
					default: 0,
					description: __(
						"Biarkan mati kalau POS harus bisa jual tanpa stok. BOM tetap kepasang untuk hitung HPP."
					),
				},
				{ fieldtype: "Column Break" },
				{
					fieldname: "replace_existing_bom",
					label: __("Ganti BOM yang sudah ada"),
					fieldtype: "Check",
					default: 0,
					description: __("Kalau mati, produk yang sudah punya BOM aktif dilewati."),
				},
			],
		});
		this.options.make();
	}

	bind() {
		this.$body.find(".imf-pi-file").on("change", (event) => {
			const file = event.target.files && event.target.files[0];
			if (!file) return;
			const reader = new FileReader();
			reader.onload = () => {
				this.csv_text = String(reader.result || "");
				this.csv_name = file.name;
				const lines = this.csv_text.split(/\r?\n/).filter((line) => line.trim()).length;
				this.$body
					.find(".imf-pi-fileinfo")
					.text(__("{0} — {1} baris terbaca", [file.name, lines]));
			};
			reader.readAsText(file);
		});

		this.$body.find(".imf-pi-dry").on("click", () => this.run(1));
		this.$body.find(".imf-pi-run").on("click", () => this.confirm_then_run());
		this.$body.find(".imf-pi-purge-check").on("click", () => this.purge(1));
		this.$body.find(".imf-pi-purge").on("click", () => this.confirm_then_purge());
	}

	confirm_then_purge() {
		const dialog = new frappe.ui.Dialog({
			title: __("Hapus seluruh katalog"),
			fields: [
				{
					fieldtype: "HTML",
					options: `<p>${__(
						"Semua Item, BOM dan Item Price akan dihapus permanen. Ketik <b>HAPUS SEMUA</b> untuk lanjut."
					)}</p>`,
				},
				{ fieldname: "confirm", label: __("Konfirmasi"), fieldtype: "Data", reqd: 1 },
			],
			primary_action_label: __("Hapus Permanen"),
			primary_action: (values) => {
				if (values.confirm !== "HAPUS SEMUA") {
					frappe.msgprint(__("Teks konfirmasi tidak cocok."));
					return;
				}
				dialog.hide();
				this.purge(0, values.confirm);
			},
		});
		dialog.show();
	}

	purge(dry_run, confirm) {
		frappe
			.call({
				method: "imogi_finance.product_import.purge_catalog",
				args: { dry_run, confirm },
				freeze: true,
				freeze_message: dry_run ? __("Menghitung...") : __("Menghapus..."),
			})
			.then((response) => {
				if (response && response.message) this.render_purge(response.message);
			});
	}

	render_purge(report) {
		const $out = this.$body.find(".imf-pi-result").empty();
		const rows = (label, counts) =>
			`<div class="imf-pi-line"><span class="k">${label}</span>: ${__("Item")} ${
				counts.items
			}, BOM ${counts.boms}, ${__("Item Price")} ${counts.item_prices}</div>`;

		$out.append(
			report.dry_run
				? `<div class="imf-pi-banner dry">${__("Belum ada yang dihapus. Ini isi katalog sekarang.")}</div>`
				: `<div class="imf-pi-banner done">${__("Katalog dibersihkan.")}</div>`
		);
		$out.append(`<div class="imf-pi-section">${rows(__("Sebelum"), report.before)}${
			report.after ? rows(__("Sesudah"), report.after) : ""
		}</div>`);

		if ((report.errors || []).length) {
			$out.append(
				`<div class="imf-pi-section"><h5>${__("Gagal dihapus")}</h5>${report.errors
					.map((e) => `<div class="imf-pi-err">✕ ${frappe.utils.escape_html(e)}</div>`)
					.join("")}</div>`
			);
		}
	}

	confirm_then_run() {
		frappe.confirm(
			__(
				"Import beneran ke database: bikin Item, BOM (langsung submit), dan Item Price. Lanjut?"
			),
			() => this.run(0)
		);
	}

	run(dry_run) {
		if (!this.csv_text) {
			frappe.msgprint(__("Pilih file CSV dulu."));
			return;
		}
		const values = this.options.get_values();
		if (!values) return;

		frappe
			.call({
				method: "imogi_finance.product_import.run_product_import",
				args: { csv_text: this.csv_text, dry_run, ...values },
				freeze: true,
				freeze_message: dry_run ? __("Mengecek...") : __("Mengimport..."),
			})
			.then((response) => {
				if (response && response.message) this.render(response.message);
			});
	}

	render(report) {
		const $out = this.$body.find(".imf-pi-result").empty();

		const banner = report.dry_run
			? `<div class="imf-pi-banner dry">${__(
					"DRY RUN — belum ada yang disimpan. Ini rencananya."
			  )}</div>`
			: `<div class="imf-pi-banner done">${__("Import selesai.")}</div>`;
		$out.append(banner);

		const summary = report.summary || {};
		const cards = [
			[__("Produk di sheet"), summary.products_in_sheet],
			[__("Famili"), summary.families],
			[__("Template"), summary.templates],
			[__("Bahan baku"), summary.raw_materials],
			[__("Sub-assembly"), summary.sub_assemblies],
			[__("Baris komponen"), summary.component_rows],
			[__("Tanpa harga jual"), summary.products_without_price],
		];
		$out.append(
			`<div class="imf-pi-cards">${cards
				.map(
					([label, value]) =>
						`<div class="imf-pi-card"><div class="num">${
							value === undefined ? "—" : value
						}</div><div class="lbl">${label}</div></div>`
				)
				.join("")}</div>`
		);

		const sections = [
			["attributes", __("Item Attribute")],
			["raw_materials", __("Bahan Baku (Item)")],
			["templates", __("Template Produk")],
			["sellables", __("Produk / Varian")],
			["boms", __("BOM")],
			["prices", __("Item Price")],
		];

		sections.forEach(([key, label]) => {
			const bucket = report[key];
			if (!bucket || !Object.keys(bucket).length) return;
			const lines = Object.keys(bucket)
				.map((action) => {
					const list = bucket[action] || [];
					return `<div class="imf-pi-line">
						<span class="k">${frappe.utils.escape_html(action)}</span>: ${list.length}
						<div class="imf-pi-codes">${frappe.utils.escape_html(list.slice(0, 60).join(", "))}${
						list.length > 60 ? " …" : ""
					}</div>
					</div>`;
				})
				.join("");
			$out.append(`<div class="imf-pi-section"><h5>${label}</h5>${lines}</div>`);
		});

		if ((report.warnings || []).length) {
			$out.append(
				`<div class="imf-pi-section"><h5>${__("Peringatan")}</h5>${report.warnings
					.map((w) => `<div class="imf-pi-warn">⚠ ${frappe.utils.escape_html(w)}</div>`)
					.join("")}</div>`
			);
		}

		if ((report.errors || []).length) {
			$out.append(
				`<div class="imf-pi-section"><h5>${__("Error")}</h5>${report.errors
					.map((e) => `<div class="imf-pi-err">✕ ${frappe.utils.escape_html(e)}</div>`)
					.join("")}</div>`
			);
		}
	}
};
