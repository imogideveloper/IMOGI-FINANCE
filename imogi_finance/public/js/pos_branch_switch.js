// Copyright (c) 2026, Imogi and contributors
//
// POS Profile is bound to the active POS Opening Entry's cash session, not a free
// setting - swapping it mid-shift without properly closing that session would post
// the next sale's stock deduction and payment account to the WRONG branch. So this
// doesn't add a quick swap: it makes the top-left branch badge (Controller's own
// page.indicator, set in set_pos_profile_status()) clickable, confirming first, then
// routes into ERPNext's own close_pos() - the same "Close the POS" menu action - so
// counting cash and closing the current branch's session stays mandatory before the
// opening-entry dialog (which lets any accessible POS Profile be picked) can start again.

frappe.provide("imogi_finance.pos_branch_switch");

(() => {
	const PATCH_FLAG = "__imf_branch_switch_patched";

	function patch() {
		const Controller = erpnext && erpnext.PointOfSale && erpnext.PointOfSale.Controller;
		if (!Controller) return false;
		if (Controller.prototype[PATCH_FLAG]) return true;

		const proto = Controller.prototype;
		proto[PATCH_FLAG] = true;

		const set_pos_profile_status = proto.set_pos_profile_status;
		proto.set_pos_profile_status = function () {
			set_pos_profile_status.call(this);
			this._imf_bind_branch_switch();
		};

		proto._imf_bind_branch_switch = function () {
			if (!this.page || !this.page.indicator) return;
			const $indicator = this.page.indicator;
			// set_indicator() replaces inner html but not this element itself, so one
			// binding (guarded) survives every later status refresh
			if ($indicator.data("imfBound")) return;
			$indicator.data("imfBound", true);
			$indicator.css("cursor", "pointer");
			$indicator.attr("title", __("Klik untuk tutup sesi & ganti cabang"));
			$indicator.on("click", () => {
				frappe.confirm(
					__(
						"Ganti cabang perlu menutup sesi kas cabang ini dulu (hitung & submit Closing Entry), baru bisa buka sesi baru pilih cabang lain. Lanjut tutup sesi sekarang?"
					),
					() => this.close_pos()
				);
			});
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
