// Copyright (c) 2026, Imogi and contributors
//
// Upstream's item card has a built-in stock badge (.item-qty-pill, green/orange/red by
// qty) but only fills it in when item.is_stock_item is true - see get_item_html() in
// pos_item_selector.js. BOM-based "paket" products are deliberately is_stock_item=0
// (their own Bin is never tracked; see pos_variant.producible_qty()), so the badge area
// renders but stays empty for exactly the items this matters most for. get_items()
// already resolves a correct actual_qty for them (recursive BOM availability, not the
// raw - always zero - Bin balance), so this just has to paint it in.
//
// The pill is scoped to non-template cards: a template (has_variants) doesn't carry one
// single stock number - its own card opens the "Pilih Varian" dialog instead
// (pos_variant.js), where each variant's own availability is already shown.
//
// An item with nothing left is also taken out of service here: the card goes grey, reads
// SOLD OUT, and stops responding to clicks. Allow Negative Stock is off, so such a sale
// would be refused at submit anyway - but by then the cashier has taken the order and the
// customer is waiting. Refusing at the card is the same answer, given before it costs
// anybody anything.
//
// Only items whose quantity means something are treated this way (imf_tracked, set in
// pos_variant.get_items): a stocked item and a BOM-based one both run out, while a service
// line like a delivery fee reads zero forever and must stay sellable.

frappe.provide("imogi_finance.pos_card_stock");

(() => {
	const PATCH_FLAG = "__imf_card_stock_patched";

	function patch() {
		const Selector = erpnext && erpnext.PointOfSale && erpnext.PointOfSale.ItemSelector;
		if (!Selector) return false;
		if (Selector.prototype[PATCH_FLAG]) return true;

		const proto = Selector.prototype;
		proto[PATCH_FLAG] = true;

		const render_item_list = proto.render_item_list;
		proto.render_item_list = function (items) {
			render_item_list.call(this, items);
			try {
				this._imf_show_stock_pill(items);
			} catch (error) {
				console.warn("imogi_finance: POS stock pill failed", error);
			}
		};

		proto._imf_show_stock_pill = function (items) {
			imf_sold_out_style();
			(items || []).forEach((item) => {
				const $card = this.$items_container.find(
					`.item-wrapper[data-item-code="${CSS.escape(item.item_code)}"]`
				);
				if (!$card.length) return;

				const qty = flt(item.actual_qty);
				const sold_out = to_int(item.imf_tracked) && qty <= 0;
				$card.toggleClass("imf-sold-out", !!sold_out);

				const $pill = $card.find(".item-qty-pill .indicator-pill");
				if (!$pill.length) return;

				if (sold_out) {
					// said on the card itself, so a template's picker is never opened on a
					// drink that cannot be made in any size either
					$pill.removeClass("green orange").addClass("red").text(__("SOLD OUT"));
					return;
				}
				if (item.is_stock_item) return; // upstream already fills these in
				if (to_int(item.has_variants)) return; // template card: no single qty to show

				const color = qty > 10 ? "green" : "orange";
				const text = Math.round(qty) > 999 ? (Math.round(qty) / 1000).toFixed(1) + "K" : qty;

				$pill.removeClass("green orange red").addClass(color).text(text);
			});
		};

		return true;
	}

	function imf_sold_out_style() {
		if (document.getElementById("imf-sold-out-style")) return;
		const style = document.createElement("style");
		style.id = "imf-sold-out-style";
		style.textContent = `
			/* pointer-events is what actually stops the sale: the click never reaches ERPNext's
			   own handler, so the item cannot be put in the cart or carried to checkout */
			.point-of-sale-app .item-wrapper.imf-sold-out {
				pointer-events: none;
				position: relative;
			}
			.point-of-sale-app .item-wrapper.imf-sold-out .item-display,
			.point-of-sale-app .item-wrapper.imf-sold-out .item-detail {
				opacity: .4;
				filter: grayscale(1);
			}
			/* the pill stays legible: it is the one part that has to be read */
			.point-of-sale-app .item-wrapper.imf-sold-out .item-qty-pill {
				opacity: 1;
				filter: none;
			}
			.point-of-sale-app .item-wrapper.imf-sold-out .item-qty-pill .indicator-pill {
				font-weight: 600;
				letter-spacing: .3px;
			}
		`;
		document.head.appendChild(style);
	}

	function to_int(value) {
		return parseInt(value || 0, 10) || 0;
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
})();
