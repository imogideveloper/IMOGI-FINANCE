// Copyright (c) 2026, Imogi and contributors
//
// POS customer nudge.
//
// Two things, both so a cashier is never interrupted by a red modal:
//
// 1. erpnext.utils.set_taxes throws "Cannot apply taxes" whenever the POS Profile's
//    tax_category lands on an invoice that has no customer yet — which is every new
//    POS bill. Inside the POS we swallow that throw, remember that taxes are pending,
//    and apply them the moment a customer is picked.
//
// 2. While a bill has no real customer an amber ⚠ sits next to the page's "..." menu.
//    Clicking it opens the customer search. It never blocks anything.
//
// Note the original throw also wipes frm.doc.tax_category on its way out; skipping it
// keeps the category on the document, which is what lets the taxes resolve later.

frappe.provide("imogi_finance.pos_customer");

(() => {
	const PATCH_FLAG = "__imf_customer_nudge_patched";
	const STYLE_ID = "imf-cust-nudge-style";
	const BTN_CLASS = "imf-cust-nudge";

	const state = {
		controller: null,
		$button: null,
		generic_customer: null,
		taxes_pending: false,
		original_set_taxes: null,
	};

	const in_pos = () => frappe.get_route_str() === "point-of-sale";

	const has_party = (doc) =>
		Boolean(doc && (doc.customer || doc.supplier || doc.lead || doc.party_name));

	function inject_style() {
		if (document.getElementById(STYLE_ID)) return;
		const style = document.createElement("style");
		style.id = STYLE_ID;
		style.textContent = `
			.${BTN_CLASS} { color: var(--text-on-light-orange, #b45309) !important; }
			.${BTN_CLASS} svg, .${BTN_CLASS} use { stroke: currentColor; }
			.${BTN_CLASS}.imf-hidden { display: none !important; }
		`;
		document.head.appendChild(style);
	}

	// ---- 1. swallow the tax modal inside the POS -------------------------------

	function patch_set_taxes() {
		if (!window.erpnext || !erpnext.utils || !erpnext.utils.set_taxes) return false;
		if (state.original_set_taxes) return true;

		state.original_set_taxes = erpnext.utils.set_taxes;
		erpnext.utils.set_taxes = function (frm, triggered_from_field) {
			if (in_pos() && !has_party(frm.doc)) {
				// the cashier has not picked anyone yet — defer instead of throwing
				state.taxes_pending = true;
				imogi_finance.pos_customer.refresh();
				return;
			}
			return state.original_set_taxes.apply(this, arguments);
		};
		return true;
	}

	function apply_pending_taxes(frm) {
		if (!state.taxes_pending || !has_party(frm?.doc)) return;
		state.taxes_pending = false;
		try {
			state.original_set_taxes(frm, "tax_category");
		} catch (error) {
			// never let a tax hiccup surface as a modal mid-sale
			console.warn("imogi_finance: deferred set_taxes failed", error);
		}
	}

	// ---- 2. the nudge icon ------------------------------------------------------

	function patch_pos_classes() {
		const POS = window.erpnext && erpnext.PointOfSale;
		if (!POS || !POS.Controller || !POS.ItemCart) return false;
		if (POS.Controller.prototype[PATCH_FLAG]) return true;
		POS.Controller.prototype[PATCH_FLAG] = true;

		// prepare_btns runs once per POS session, after this.page exists
		const prepare_btns = POS.Controller.prototype.prepare_btns;
		POS.Controller.prototype.prepare_btns = function () {
			prepare_btns.call(this);
			imogi_finance.pos_customer.mount(this);
		};

		// the cart redraws the customer area on every pick and on every clear
		["update_customer_section", "reset_customer_selector"].forEach((method) => {
			const original = POS.ItemCart.prototype[method];
			POS.ItemCart.prototype[method] = function () {
				const out = original.apply(this, arguments);
				// ERPNext runs these inside frappe.run_serially between dom.freeze() and
				// dom.unfreeze() (pos_controller.make_new_invoice). Anything thrown here
				// breaks that chain and strands the white overlay, so nothing may escape.
				try {
					apply_pending_taxes(this.events && this.events.get_frm && this.events.get_frm());
					imogi_finance.pos_customer.refresh();
				} catch (error) {
					console.warn("imogi_finance: POS customer nudge failed", error);
				}
				return out;
			};
		});

		inject_style();
		return true;
	}

	function patch_all() {
		const a = patch_set_taxes();
		const b = patch_pos_classes();
		return a && b;
	}

	// set_taxes lives in the always-loaded erpnext bundle, the POS classes do not —
	// so keep trying until both are in place
	(function bootstrap() {
		patch_set_taxes();
		let attempts = 0;
		const timer = setInterval(() => {
			if (patch_all() || ++attempts > 200) clearInterval(timer);
		}, 100);
	})();

	$(document).on("page-change", () => {
		if (in_pos()) patch_all();
	});

	imogi_finance.pos_customer.mount = function (controller) {
		state.controller = controller;
		state.taxes_pending = state.taxes_pending || !has_party(controller.frm?.doc);

		if (!state.$button) {
			state.$button = controller.page.add_action_icon(
				"es-line-alert-triangle",
				() => imogi_finance.pos_customer.open_selector(),
				BTN_CLASS,
				__("Pelanggan belum dicatat — klik untuk isi")
			);
		}

		// the placeholder is whatever the POS Profile pre-fills, if anything
		frappe.db
			.get_value("POS Profile", controller.pos_profile, "customer")
			.then((response) => {
				state.generic_customer = (response.message || {}).customer || null;
				imogi_finance.pos_customer.refresh();
			});
	};

	imogi_finance.pos_customer.refresh = function () {
		if (!state.$button) return;

		const current = state.controller?.frm?.doc?.customer || null;
		const nobody = !current;
		const placeholder = Boolean(
			state.generic_customer && current && current === state.generic_customer
		);

		state.$button.toggleClass("imf-hidden", !(nobody || placeholder));
		state.$button.attr(
			"title",
			nobody
				? __("Pelanggan belum dipilih — klik untuk isi")
				: __("Pelanggan belum dicatat — klik untuk isi")
		);
	};

	imogi_finance.pos_customer.open_selector = function () {
		const cart = state.controller?.cart;
		if (!cart) return;
		// clears any placeholder and focuses the search box
		cart.reset_customer_selector();
	};
})();
