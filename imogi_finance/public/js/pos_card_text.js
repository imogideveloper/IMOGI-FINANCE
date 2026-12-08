// Copyright (c) 2026, Imogi and contributors
//
// Upstream's item card hard-truncates the name to 18 characters (frappe.ellipsis(item_name,
// 18) in pos_item_selector.js's own HTML string) before it ever reaches the DOM, so a CSS
// fix alone can't recover it - the text itself is already cut. render_item_list(items) still
// has the untouched names in `items`, so after upstream renders, this writes the full name
// back into each card and lets it wrap instead of clipping.

frappe.provide("imogi_finance.pos_card_text");

(() => {
	const PATCH_FLAG = "__imf_card_text_patched";
	const STYLE_ID = "imf-card-text-style";

	// Upstream's selector is .item-wrapper > .item-detail > .item-name (one level deeper
	// than it looks) with overflow:hidden; white-space:nowrap - that's the actual rule
	// doing the clipping, not an ellipsis, which is why no "..." ever showed.
	const STYLE = `
		.point-of-sale-app .items-selector .items-container .item-wrapper .item-detail .item-name {
			white-space: normal;
			overflow: visible;
			text-overflow: clip;
			word-break: break-word;
			height: auto;
		}
		.point-of-sale-app .items-selector .items-container .item-wrapper .item-detail {
			height: auto;
			min-height: 3.5rem;
			padding-top: var(--padding-xs);
			padding-bottom: var(--padding-xs);
		}
	`;

	function inject_style() {
		if (document.getElementById(STYLE_ID)) return;
		const style = document.createElement("style");
		style.id = STYLE_ID;
		style.textContent = STYLE;
		document.head.appendChild(style);
	}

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
				this._imf_restore_full_item_names(items);
			} catch (error) {
				console.warn("imogi_finance: POS card text fix failed", error);
			}
		};

		proto._imf_restore_full_item_names = function (items) {
			(items || []).forEach((item) => {
				if (!item.item_name) return;
				const $name = this.$items_container
					.find(`.item-wrapper[data-item-code="${item.item_code}"]`)
					.find(".item-name");
				if ($name.length) $name.text(item.item_name).attr("title", item.item_name);
			});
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
})();
