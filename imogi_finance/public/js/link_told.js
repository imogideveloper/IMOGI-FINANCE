// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

// A Link field's list tells each document apart by itself, on every form, filter and dialog: its date and amount in columns beside its
// name, the rest under it (link_told.py: `told`), so no other page is opened to look it up. A list that is not told stays Frappe's.
// Frappe's "Filtered by" text only when there is nothing to choose, to say why; Customer Guarantee's in its own words.
(() => {
	const NONE = {
		"CG Register.bank_transaction": "Tidak ada uang masuk yang belum dicocokkan atau didaftarkan.",
		"CG Register.journal_entry": "Tidak ada jurnal di akun CG yang belum didaftarkan.",
		"CG Clearing.cg_register": "Tidak ada CG yang cocok dan masih punya sisa.",
		"CG Clearing.customer": "Customer tidak ditemukan.",
		"CG Clearing.customer_receipt": "Tidak ada Customer Receipt yang masih terbuka untuk customer ini.",
		"CG Clearing.sales_order": "Tidak ada Sales Order yang masih bisa dibayar untuk customer ini.",
		"CG Clearing.target_account": "Tidak ada akun yang cocok. Daftarnya diatur di CG Settings, bagian Allowed Accounts.",
		"CG Clearing.existing_transfer": "Tidak ada transfer dengan nilai yang sama dalam 31 hari.",
		"CG Clearing.transfer_out": "Tidak ada mutasi keluar dengan nilai yang sama dalam 31 hari.",
		"CG Clearing Invoice.sales_invoice": "Tidak ada invoice yang belum lunas untuk customer ini.",
	};
	const esc = (text) => frappe.utils.escape_html(String(text ?? ""));

	function draw(row) {
		const [first, second, more] = row.told;
		const name = row.label || row.value;
		// (shown by its title: its number under it)
		const under = [name !== row.value && row.value, more].filter(Boolean).join(" · ");
		const columns = first || second ? `<span>${esc(first)}</span><span>${esc(second)}</span>` : "";
		return `<div class="imf-told${columns ? " columns" : ""}"><b title="${esc(name)}">${esc(name)}</b>${columns}${under ? `<small title="${esc(under)}">${esc(under)}</small>` : ""}</div>`;
	}

	function patch() {
		const Link = frappe.ui?.form?.ControlLink;
		if (!Link || Link.prototype._imf_told) return;
		Link.prototype._imf_told = true;
		const setup = Link.prototype.setup_awesomeplete;
		Link.prototype.setup_awesomeplete = function (...args) {
			setup.apply(this, args);
			const none = NONE[`${this.df?.parent}.${this.df?.fieldname}`];
			if (none) this.df.filter_description = __(none);
			const list = this.awesomplete;
			const item = list?.item;
			if (!item) return;
			list.item = function (choice, ...rest) {
				const element = item.call(this, choice, ...rest);
				const row = this.get_item(choice.value);
				if (row?.told) element.innerHTML = draw(row);
				else if (row?.value === "filter_description__link_option") element.hidden = this._list.some(({ told }) => told);
				return element;
			};
			// (wider than its field: at the right edge of the screen it opens to the left; measured with what it holds now)
			const evaluate = list.evaluate;
			list.evaluate = function () {
				evaluate.call(this);
				if (!this.ul.querySelector(".imf-told")) return;
				this.ul.classList.remove("awesomplete-align-right");
				this.ul.classList.toggle("awesomplete-align-right", this.ul.getBoundingClientRect().right > window.innerWidth);
			};
		};
	}
	patch();
	$(document).on("app_ready", patch);

	$("<style>")
		.text(
			`.awesomplete > ul:has(.imf-told) { min-width: min(400px, 88vw); }
			.awesomplete > ul:has(.imf-told.columns) { min-width: min(460px, 88vw); }
			.imf-told { display: grid; gap: 1px 16px; padding: 2px 0; font-variant-numeric: tabular-nums; }
			.imf-told.columns { grid-template-columns: minmax(0, 1fr) minmax(82px, auto) minmax(112px, auto); }
			.imf-told > * { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
			.imf-told b { font-weight: 500; color: #2563b8; }
			html[data-theme="dark"] .imf-told b { color: #7fb0f2; }
			.imf-told span:nth-of-type(2) { text-align: right; }
			.imf-told small { grid-column: 1 / -1; font-size: 12px; color: var(--text-muted); }`
		)
		.appendTo(document.head);
})();
