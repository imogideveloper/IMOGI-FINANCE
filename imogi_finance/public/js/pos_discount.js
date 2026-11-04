// Copyright (c) 2026, Imogi and contributors
//
// POS cart: "Add Discount" opens a list of named discounts instead of an empty percentage box.
//
// Upstream's control is a free Data field -- whatever the cashier types becomes the discount.
// The outlets do not work that way: there are standing arrangements (Karyawan 30%, Padel 15%)
// and a typed number is just an opportunity to get one of them wrong. The list comes from the
// IMOGI POS Discount doctype, so the percentages live in one place and can be changed, disabled
// or limited to certain outlets without touching code.
//
// Two things are deliberately kept: "Lainnya…" hands straight back to upstream's free-text field
// so a one-off discount is still possible, and the chosen percentage is written to
// `additional_discount_percentage` exactly as before -- nothing downstream can tell the
// difference between a picked discount and a typed one.
//
// Which arrangement was chosen is recorded too, in imf_discount_type. A POS Invoice posts no
// ledger entry of its own and consolidation flattens the discount into the item rate, so this
// field is the only thing left afterwards that says where the potongan belongs in the chart of
// accounts -- pos_discount.py reads it when it writes the reclass entry.
//
// Nothing is offered where nothing is configured: with no rows for this POS Profile the original
// control is shown untouched, so the feature cannot take away what was already there.

frappe.provide("imogi_finance.pos_discount");

(() => {
	const PATCH_FLAG = "__imf_pos_discount_patched";
	const OTHER = "__imf_other__";
	const NONE = "__imf_none__";
	const cache = {};

	function load(pos_profile) {
		const key = pos_profile || "";
		if (cache[key]) return cache[key];
		cache[key] = frappe
			.call({
				method: "imogi_finance.pos_discount.get_discounts",
				args: { pos_profile: pos_profile || null },
			})
			.then((response) => (response && response.message) || [])
			.catch((error) => {
				// a till that cannot reach the list must still be able to discount by hand
				console.warn("imogi_finance: POS discount list failed", error);
				return [];
			});
		return cache[key];
	}

	function patch() {
		const Cart = erpnext && erpnext.PointOfSale && erpnext.PointOfSale.ItemCart;
		if (!Cart) return false;
		if (Cart.prototype[PATCH_FLAG]) return true;

		const proto = Cart.prototype;
		proto[PATCH_FLAG] = true;

		const show_discount_control = proto.show_discount_control;

		proto.show_discount_control = function () {
			const me = this;
			const frm = this.events && this.events.get_frm && this.events.get_frm();
			const profile = frm && frm.doc && frm.doc.pos_profile;

			load(profile).then((rows) => {
				if (!rows.length) {
					show_discount_control.call(me);
					return;
				}
				me._imf_discount_picker(rows, show_discount_control);
			});
		};

		proto._imf_discount_picker = function (rows, fallback) {
			const me = this;
			const frm = this.events.get_frm();

			this.$add_discount_elem.css({ padding: "0px", border: "none" });
			this.$add_discount_elem.html(`<div class="add-discount-field"></div>`);

			// keyed by title (the docname), so the choice can be stored and not just its number
			const by_title = {};
			const options = [{ label: __("Pilih jenis diskon"), value: "" }];
			rows.forEach((row) => {
				by_title[row.title] = row;
				options.push({
					label: `${row.title} — ${format_number(row.discount_percentage)}%`,
					value: row.title,
				});
			});
			options.push({ label: __("Tanpa diskon"), value: NONE });
			options.push({ label: __("Lainnya…"), value: OTHER });

			this.discount_field = frappe.ui.form.make_control({
				df: {
					label: __("Discount"),
					fieldtype: "Select",
					options: options,
					input_class: "input-xs",
					onchange: function () {
						if (this.value === OTHER) {
							// upstream's own control, with its own validation and placeholder.
							// A hand-typed discount belongs to no arrangement, so the type is cleared
							// and no reclass entry will be written for it.
							me._imf_set_type(frm, null);
							me.discount_field = undefined;
							fallback.call(me);
							return;
						}
						if (this.value === "") return;

						if (this.value === NONE) {
							me._imf_set_type(frm, null);
							frappe.model.set_value(
								frm.doc.doctype,
								frm.doc.name,
								"additional_discount_percentage",
								0
							);
							me.hide_discount_control(0);
							return;
						}

						const row = by_title[this.value];
						const pct = row ? flt(row.discount_percentage) : 0;
						me._imf_set_type(frm, row ? row.title : null);
						frappe.model.set_value(
							frm.doc.doctype,
							frm.doc.name,
							"additional_discount_percentage",
							pct
						);
						// 0 collapses the box back to "Add Discount", which is what no discount means
						me.hide_discount_control(pct);
					},
				},
				parent: this.$add_discount_elem.find(".add-discount-field"),
				render_input: true,
			});
			this.discount_field.toggle_label(false);
			if (this.discount_field.$input) this.discount_field.$input.trigger("focus");
		};

		proto._imf_set_type = function (frm, title) {
			// only where the field exists: the custom field is on POS Invoice, and a site that
			// bills straight to Sales Invoice has nothing to set
			if (!frm || !frm.doc || !frappe.meta.has_field(frm.doc.doctype, "imf_discount_type")) return;
			frappe.model.set_value(frm.doc.doctype, frm.doc.name, "imf_discount_type", title || "");
		};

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
