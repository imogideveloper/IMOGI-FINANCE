// Copyright (c) 2026, Imogi and contributors
//
// POS item grid. The server side (imogi_finance/pos_variant.py) makes the grid show one
// card per variant template; this file turns a click on such a card into a size dialog,
// asks for the whole catalogue instead of the first 40, and makes a product photo fill
// its card instead of floating inside it.
//
// ItemSelector lives in the lazily-loaded point-of-sale bundle, so the prototype
// patch waits for the class to exist before applying — once, globally.

frappe.provide("imogi_finance.pos_variant");

(() => {
	const PATCH_FLAG = "__imf_variant_patched";
	const STYLE_ID = "imf-variant-style";

	// Upstream's load_items_data() asks get_items for one page of 40 and never pages
	// again — there is no scroll loader in pos_item_selector.js and `start` is never
	// incremented. With a catalogue bigger than that, everything past the 40th item is
	// reachable only through search. Ask for the whole catalogue in one go instead.
	const CATALOG_PAGE_LENGTH = 500;

	const to_int = (value) => parseInt(value || 0, 10) || 0;

	const STYLE = `
		.imf-vp-modal .modal-dialog { max-width: 680px; }
		.imf-vp-modal .modal-body { padding: 0 0 var(--padding-md); }
		.imf-vp-modal .modal-header { border-bottom: 1px solid var(--border-color); }

		.imf-vp-hero {
			display: flex; align-items: center; gap: 14px;
			padding: 16px var(--padding-md);
			border-bottom: 1px solid var(--border-color);
		}
		.imf-vp-thumb {
			width: 56px; height: 56px; flex: 0 0 56px;
			border-radius: var(--border-radius-md, 8px);
			background: var(--control-bg); color: var(--text-muted);
			display: flex; align-items: center; justify-content: center;
			font-weight: 600; font-size: 16px; letter-spacing: .5px;
			overflow: hidden;
		}
		.imf-vp-thumb img { width: 100%; height: 100%; object-fit: cover; }
		.imf-vp-headline { min-width: 0; }
		.imf-vp-title {
			font-size: 15px; font-weight: 600; color: var(--text-color);
			overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
		}
		.imf-vp-sub { font-size: 12px; color: var(--text-muted); margin-top: 2px; }

		.imf-vp-group { padding: 14px var(--padding-md) 0; }
		.imf-vp-group-label {
			font-size: 11px; font-weight: 600; letter-spacing: .6px;
			text-transform: uppercase; color: var(--text-muted); margin-bottom: 8px;
		}
		.imf-vp-options { display: flex; flex-wrap: wrap; gap: 8px; }

		.imf-vp-option {
			appearance: none; cursor: pointer; text-align: center;
			flex: 1 1 0; min-width: 96px; min-height: 54px;
			padding: 8px 10px;
			border: 1px solid var(--border-color);
			border-radius: var(--border-radius-md, 8px);
			background: var(--fg-color); color: var(--text-color);
			display: flex; flex-direction: column; justify-content: center; align-items: center; gap: 2px;
			transition: border-color .12s ease, background-color .12s ease;
		}
		.imf-vp-option:hover:not(:disabled):not(.is-selected) { border-color: var(--text-muted); }
		.imf-vp-option-value { font-size: 14px; font-weight: 600; line-height: 1.2; }
		.imf-vp-option-price { font-size: 12px; color: var(--text-muted); line-height: 1.2; white-space: nowrap; }

		.imf-vp-option.is-selected {
			border-color: var(--primary, #2490ef);
			background: var(--primary, #2490ef);
			color: #fff;
		}
		.imf-vp-option.is-selected .imf-vp-option-price { color: rgba(255,255,255,.82); }

		.imf-vp-option:disabled { opacity: .4; cursor: not-allowed; }
		.imf-vp-option:disabled .imf-vp-option-value { text-decoration: line-through; }

		.imf-vp-summary {
			margin: 16px var(--padding-md) 0;
			padding: 12px 14px;
			border-radius: var(--border-radius-md, 8px);
			background: var(--control-bg);
			display: flex; align-items: center; justify-content: space-between; gap: 12px;
		}
		.imf-vp-summary-code {
			font-size: 12px; color: var(--text-muted);
			overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
		}
		.imf-vp-summary-stock { font-size: 12px; color: var(--text-muted); margin-top: 2px; }
		/* why the number above is what it is; a footnote, never competing with the price */
		.imf-vp-summary-why {
			font-size: 11px; color: var(--text-muted); margin-top: 2px; opacity: .85;
			overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 320px;
		}
		.imf-vp-summary-price {
			font-size: 20px; font-weight: 700; color: var(--text-color);
			white-space: nowrap;
		}

		.imf-vp-alert {
			margin: 10px var(--padding-md) 0;
			font-size: 12px; line-height: 1.45;
			color: var(--text-on-light-red, #b03030);
		}
		.imf-vp-alert:empty { display: none; }

		.imf-vp-modal .modal-footer .btn-primary { min-width: 180px; }

		/* Upstream insets the picture by --margin-sm (10px) and locks its box to 8rem tall
		   while letting the image keep its own ratio, so a square photo either floats with
		   white above and below or gets its top and bottom cropped away.
		   The fix is to let the BOX follow the picture instead of the other way round: drop
		   the inset and give it a square aspect ratio, which is what every product photo
		   here is (768x768). A square image then fills a square box exactly — edge to edge
		   with nothing cut off — and the result holds at any window size.
		   Five classes deep to match upstream's own nesting; this sheet is appended to
		   <head> after it, so the tie goes to us without needing !important. */
		.point-of-sale-app .items-selector .items-container .item-wrapper .item-display {
			margin: 0;
			height: auto;
			min-height: 0;
			aspect-ratio: 1 / 1;
			border-radius: var(--border-radius-md) var(--border-radius-md) 0 0;
		}
		.point-of-sale-app .items-selector .items-container .item-wrapper .item-display > img {
			width: 100%;
			height: 100%;
			object-fit: cover;
			border-radius: inherit;
		}

		.item-wrapper.imf-variant-item { position: relative; }
		.item-wrapper.imf-variant-item::after {
			content: "⌄";
			position: absolute; top: 6px; left: 8px;
			font-size: 11px; line-height: 1;
			padding: 1px 7px 3px; border-radius: 10px;
			background: var(--control-bg); color: var(--text-muted);
		}
	`;

	function inject_style() {
		if (document.getElementById(STYLE_ID)) return;
		const style = document.createElement("style");
		style.id = STYLE_ID;
		style.textContent = STYLE;
		document.head.appendChild(style);
	}

	// ItemSelector.inti_component calls the async load_items_data() and then
	// bind_events() synchronously, so bind_events can already have run by the time
	// this file patches the prototype. Wrapping is therefore done from both ends and
	// guarded per instance — whichever happens first wins, the other is a no-op.
	function ensure_wrapped(selector) {
		if (!selector || !selector.events || selector.events.__imf_wrapped) return;

		const select_item = selector.events.item_selected;
		if (typeof select_item !== "function") return;

		selector.events.item_selected = function (args) {
			const item_code = args && args.item && args.item.item_code;
			if (item_code && selector._imf_templates && selector._imf_templates[item_code]) {
				imogi_finance.pos_variant.open(selector, item_code, (variant) =>
					select_item({ field: "qty", value: "+1", item: variant })
				);
				return;
			}
			return select_item.apply(this, arguments);
		};
		selector.events.__imf_wrapped = true;
	}

	function patch() {
		const Selector = erpnext && erpnext.PointOfSale && erpnext.PointOfSale.ItemSelector;
		if (!Selector) return false;
		if (Selector.prototype[PATCH_FLAG]) return true;

		const proto = Selector.prototype;
		proto[PATCH_FLAG] = true;

		const get_items = proto.get_items;
		proto.get_items = function (args = {}) {
			if (args.page_length === undefined) args.page_length = CATALOG_PAGE_LENGTH;
			return get_items.call(this, args);
		};

		const render_item_list = proto.render_item_list;
		proto.render_item_list = function (items) {
			this._imf_templates = this._imf_templates || {};
			(items || []).forEach((item) => {
				if (to_int(item.has_variants)) this._imf_templates[item.item_code] = true;
			});
			render_item_list.call(this, items);
			// the POS calls this from promise chains that end in frappe.dom.unfreeze();
			// an exception here would leave the screen frozen white, so it is contained
			try {
				this._imf_mark_template_cards();
				// repairs the instance when bind_events ran before this patch landed
				ensure_wrapped(this);
			} catch (error) {
				console.warn("imogi_finance: POS variant decoration failed", error);
			}
		};

		proto._imf_mark_template_cards = function () {
			const templates = this._imf_templates || {};
			this.$items_container.find(".item-wrapper").each((_index, element) => {
				const $card = $(element);
				if (templates[$card.attr("data-item-code")]) $card.addClass("imf-variant-item");
			});
		};

		// The delegated `.item-wrapper` handler is bound on $component by the original
		// bind_events, so a second click handler would always fire after the item is
		// already in the cart. Wrapping the callback it invokes is the clean seam.
		const bind_events = proto.bind_events;
		proto.bind_events = function () {
			bind_events.call(this);
			ensure_wrapped(this);
		};

		inject_style();
		return true;
	}

	function patch_when_ready() {
		if (patch()) return;
		let attempts = 0;
		const timer = setInterval(() => {
			if (patch() || ++attempts > 100) clearInterval(timer);
		}, 100);
	}

	$(document).on("page-change", () => {
		if (frappe.get_route_str() === "point-of-sale") patch_when_ready();
	});

	imogi_finance.pos_variant.open = function (selector, template, add_to_cart) {
		const doc = selector.events.get_frm().doc;
		const price_list = (doc && doc.selling_price_list) || selector.price_list;

		frappe
			.call({
				method: "imogi_finance.pos_variant.get_variant_options",
				args: { template, price_list, pos_profile: selector.pos_profile },
				freeze: true,
			})
			.then((response) => {
				if (!response || !response.message) return;
				// the shortage lookup needs the outlet, and only the caller knows it
				response.message.pos_profile = selector.pos_profile;
				show_dialog(response.message, add_to_cart);
			});
	};

	/** The variant whose attributes match `selection` exactly, or null. */
	function variant_for(config, selection) {
		return (
			config.variants.find((variant) =>
				config.attributes.every(
					(attr) => (variant.attributes || {})[attr.attribute] === selection[attr.attribute]
				)
			) || null
		);
	}

	function hero_html(config) {
		const thumb = config.image
			? `<img src="${frappe.utils.escape_html(config.image)}" alt="" />`
			: frappe.utils.escape_html(frappe.get_abbr(config.item_name || config.item_code));
		const count = config.variants.length;

		return `<div class="imf-vp-hero">
			<div class="imf-vp-thumb">${thumb}</div>
			<div class="imf-vp-headline">
				<div class="imf-vp-title">${frappe.utils.escape_html(config.item_name || config.item_code)}</div>
				<div class="imf-vp-sub">${__("{0} pilihan tersedia", [count])}</div>
			</div>
		</div>`;
	}

	function groups_html(config) {
		return config.attributes
			.map((attr) => {
				const options = attr.values
					.map(
						(value) => `<button type="button" class="imf-vp-option"
							data-attribute="${frappe.utils.escape_html(attr.attribute)}"
							data-value="${frappe.utils.escape_html(value)}">
							<span class="imf-vp-option-value">${frappe.utils.escape_html(value)}</span>
							<span class="imf-vp-option-price"></span>
						</button>`
					)
					.join("");

				return `<div class="imf-vp-group">
					<div class="imf-vp-group-label">${frappe.utils.escape_html(attr.attribute)}</div>
					<div class="imf-vp-options">${options}</div>
				</div>`;
			})
			.join("");
	}

	function body_html(config) {
		return `<div class="imf-vp">
			${hero_html(config)}
			${groups_html(config)}
			<div class="imf-vp-summary">
				<div>
					<div class="imf-vp-summary-code"></div>
					<div class="imf-vp-summary-stock"></div>
					<div class="imf-vp-summary-why"></div>
				</div>
				<div class="imf-vp-summary-price"></div>
			</div>
			<div class="imf-vp-alert"></div>
		</div>`;
	}

	function show_dialog(config, add_to_cart) {
		const selection = {};
		config.attributes.forEach((attr) => {
			selection[attr.attribute] = attr.values[0];
		});

		const dialog = new frappe.ui.Dialog({
			title: __("Pilih Varian"),
			fields: [{ fieldtype: "HTML", fieldname: "body" }],
			primary_action_label: __("Tambah ke Keranjang"),
			primary_action: () => {
				const variant = variant_for(config, selection);
				if (!variant) return;
				dialog.hide();
				add_to_cart({
					item_code: variant.item_code,
					uom: variant.uom,
					rate: variant.rate,
					stock_uom: variant.stock_uom,
					batch_no: undefined,
					serial_no: undefined,
				});
			},
		});

		dialog.$wrapper.addClass("imf-vp-modal");

		const $body = dialog.fields_dict.body.$wrapper;
		$body.html(body_html(config));

		$body.on("click", ".imf-vp-option", function () {
			const $option = $(this);
			if ($option.is(":disabled")) return;
			selection[$option.data("attribute")] = String($option.data("value"));
			refresh();
		});

		function refresh() {
			const picked = variant_for(config, selection);

			$body.find(".imf-vp-option").each((_index, element) => {
				const $option = $(element);
				const attribute = String($option.data("attribute"));
				const value = String($option.data("value"));
				// price this option against the other attributes as they stand now, so a
				// combination that has no variant behind it reads as unavailable
				const candidate = variant_for(config, { ...selection, [attribute]: value });

				$option.toggleClass("is-selected", selection[attribute] === value);
				$option.prop("disabled", !candidate);
				$option
					.find(".imf-vp-option-price")
					.text(
						candidate
							? candidate.has_rate
								? format_currency(candidate.rate, config.currency)
								: __("belum ada harga")
							: __("tidak tersedia")
					);
			});

			$body
				.find(".imf-vp-summary-code")
				.text(picked ? picked.item_code : __("Kombinasi ini belum punya varian"));
			$body
				.find(".imf-vp-summary-stock")
				.text(picked ? __("Stok: {0}", [format_number(picked.actual_qty, null, 0)]) : "");
			render_why(picked);
			$body
				.find(".imf-vp-summary-price")
				.text(picked ? format_currency(picked.rate, config.currency) : "—");

			$body
				.find(".imf-vp-alert")
				.text(
					picked && !picked.has_rate
						? __("Harga belum diatur untuk varian ini — masuk keranjang dengan rate 0.")
						: ""
				);

			dialog.get_primary_btn().prop("disabled", !picked);
			dialog
				.get_primary_btn()
				.text(
					picked && picked.has_rate
						? `${__("Tambah")} · ${format_currency(picked.rate, config.currency)}`
						: __("Tambah ke Keranjang")
				);
		}

		// Which ingredient caps this variant. Asked per variant and remembered for the life of the
		// dialog: a cashier flicks between sizes, and asking again each time would put the till at
		// the mercy of the network for something that is only a footnote.
		const why_cache = {};

		function paint_why(blocker) {
			$body.find(".imf-vp-summary-why").text(
				blocker
					? __("Dibatasi {0} · sisa {1} {2}", [
							blocker.item_name || blocker.item_code,
							format_number(blocker.stock, null, 1),
							blocker.uom || "",
					  ])
					: ""
			);
		}

		function render_why(picked) {
			if (!picked) return paint_why(null);
			const code = picked.item_code;
			if (code in why_cache) return paint_why(why_cache[code]);

			paint_why(null);
			frappe
				.xcall("imogi_finance.pos_shortage.limiting_ingredient", {
					item_code: code,
					pos_profile: config.pos_profile,
				})
				.then((info) => {
					why_cache[code] = (info && info.blocker) || null;
					// the cashier may have switched size while this was in flight
					const current = variant_for(config, selection);
					if (current && current.item_code === code) paint_why(why_cache[code]);
				})
				.catch(() => {
					// a missing footnote must never break the sale
					why_cache[code] = null;
				});
		}

		dialog.show();
		refresh();
	}
})();
