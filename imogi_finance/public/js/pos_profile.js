// Copyright (c) 2026, Imogi and contributors
//
// Badge picker for an outlet's catalogue. Every item-code prefix in the system is a
// toggleable badge; the ones switched on are written into imogi_item_prefixes, which
// imogi_finance.pos_variant.get_items applies to the POS grid.
//
// Nothing selected means the outlet sells everything — an outlet is only ever
// narrowed on purpose, so a freshly created profile is never accidentally empty.

frappe.ui.form.on("POS Profile", {
	refresh(frm) {
		render_prefix_picker(frm);
	},

	imogi_item_prefixes(frm) {
		// keep the badges honest if someone types into the field directly
		render_prefix_picker(frm);
	},

	onload(frm) {
		// Without a query of its own the picker offers every Item there is, raw materials included,
		// and none of those can be sold at a till. Offer what an outlet could actually put on a card.
		// Only paket/promo items -- an item with a Product Bundle behind it. A plain filter here
		// would still offer all 401 sellable items, which is every drink and dish the outlet's
		// prefix already admits.
		// the PARENT fieldname: a Table MultiSelect is a link control, not a grid, so the
		// three-argument set_query(child_field, parent_field, fn) does not apply to it
		frm.set_query("imogi_extra_items", () => ({
			query: "imogi_finance.pos_variant.promo_items",
		}));
	},
});

function parse_prefixes(value) {
	return (value || "")
		.replace(/\n/g, ",")
		.split(",")
		.map((part) => part.trim().toUpperCase())
		.filter(Boolean);
}

function render_prefix_picker(frm) {
	const wrapper = frm.fields_dict.imogi_prefix_picker;
	if (!wrapper) return;

	inject_style();

	frappe
		.call({ method: "imogi_finance.pos_variant.get_item_code_prefixes" })
		.then((response) => {
			const available = (response && response.message) || [];
			draw(frm, wrapper.$wrapper, available);
		});
}

function draw(frm, $wrapper, available) {
	const selected = new Set(parse_prefixes(frm.doc.imogi_item_prefixes));
	const all_on = selected.size === 0;

	if (!available.length) {
		$wrapper.html(
			`<div class="imf-pp-empty text-muted">${__(
				"Belum ada item dengan kode berawalan, mis. DS-001."
			)}</div>`
		);
		return;
	}

	const badges = available
		.map((row) => {
			const on = selected.has(row.prefix);
			return `<button type="button" class="imf-pp-badge ${on ? "is-on" : ""}"
						data-prefix="${frappe.utils.escape_html(row.prefix)}">
						<span class="imf-pp-code">${frappe.utils.escape_html(row.prefix)}</span>
						<span class="imf-pp-count">${row.items}</span>
					</button>`;
		})
		.join("");

	const summary = all_on
		? __("Semua produk tampil di POS. Pilih prefix untuk membatasi.")
		: __("Hanya {0} yang tampil di POS.", [[...selected].join(", ")]);

	$wrapper.html(`
		<div class="imf-pp">
			<div class="imf-pp-title">${__("Katalog Produk")}</div>
			<div class="imf-pp-label">${__("Prefix kode item yang dijual outlet ini")}</div>
			<div class="imf-pp-badges">${badges}</div>
			<div class="imf-pp-summary ${all_on ? "is-all" : ""}">${summary}</div>
			${
				all_on
					? ""
					: `<button type="button" class="btn btn-xs btn-default imf-pp-clear">${__(
							"Tampilkan semua"
					  )}</button>`
			}
		</div>
	`);

	$wrapper.find(".imf-pp-badge").on("click", function () {
		const prefix = String($(this).data("prefix"));
		const next = new Set(parse_prefixes(frm.doc.imogi_item_prefixes));
		next.has(prefix) ? next.delete(prefix) : next.add(prefix);
		frm.set_value("imogi_item_prefixes", [...next].join(","));
	});

	$wrapper.find(".imf-pp-clear").on("click", () => frm.set_value("imogi_item_prefixes", ""));
}

function inject_style() {
	if (document.getElementById("imf-pp-style")) return;
	const style = document.createElement("style");
	style.id = "imf-pp-style";
	style.textContent = `
		.imf-pp-title {
			font-size: 14px; font-weight: 600; color: var(--text-color); margin-bottom: 2px;
		}
		.imf-pp-label {
			font-size: 11px; font-weight: 600; letter-spacing: .5px; text-transform: uppercase;
			color: var(--text-muted); margin-bottom: 8px;
		}
		.imf-pp-badges { display: flex; flex-wrap: wrap; gap: 8px; }
		.imf-pp-badge {
			appearance: none; cursor: pointer;
			display: inline-flex; align-items: center; gap: 7px;
			padding: 6px 12px; border-radius: 999px;
			border: 1px solid var(--border-color);
			background: var(--fg-color); color: var(--text-color);
			font-size: 13px; line-height: 1.2;
			transition: border-color .12s ease, background-color .12s ease;
		}
		.imf-pp-badge:hover:not(.is-on) { border-color: var(--text-muted); }
		.imf-pp-code { font-weight: 600; }
		.imf-pp-count {
			font-size: 11px; padding: 1px 7px; border-radius: 999px;
			background: var(--control-bg); color: var(--text-muted);
		}
		.imf-pp-badge.is-on {
			border-color: var(--primary, #2490ef);
			background: var(--primary, #2490ef);
			color: #fff;
		}
		.imf-pp-badge.is-on .imf-pp-count { background: rgba(255,255,255,.22); color: #fff; }
		.imf-pp-summary { margin-top: 10px; font-size: 12px; color: var(--text-color); }
		.imf-pp-summary.is-all { color: var(--text-muted); }
		.imf-pp-clear { margin-top: 8px; }
		.imf-pp-empty { font-size: 12px; }
	`;
	document.head.appendChild(style);
}
