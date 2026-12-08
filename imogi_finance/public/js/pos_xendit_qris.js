// Copyright (c) 2026, Imogi and contributors
//
// QRIS on the POS payment screen: choosing the "QRIS NEW" payment method asks Xendit for a
// QR covering whatever's still owed, shows it, and waits - no document is created or
// submitted here.
//
// It used to be a button of our own under Complete Order, which was wrong twice over. The
// cashier had already picked a payment method, so a second control asking for the same
// decision read as a different payment; and the button was injected in prepare_dom, which
// has usually already run by the time the lazily-loaded POS bundle gives us the class to
// patch - so it appeared or not depending on which won the race. ERPNext's own Payment screen already listens for a "process_phone_payment"
// realtime event and calls events.submit_invoice() itself when it arrives (see
// setup_listener_for_payments() in pos_payment.js) - that's the exact same path "Complete
// Order" uses, so the server side (imogi_finance/xendit_qris.py) just publishes that event
// once Xendit confirms payment, and the usual submit (and every on_submit hook) runs for
// real, once.
//
// Same prototype-patch pattern as pos_variant.js: erpnext.PointOfSale.Payment lives in the
// lazily-loaded POS bundle, so the patch waits for the class to exist, then applies once.

frappe.provide("imogi_finance.pos_xendit_qris");

(() => {
	const PATCH_FLAG = "__imf_xendit_patched";
	const POLL_MS = 4000;
	// the Mode of Payment the QR settles against; its row carries the amount Xendit confirms
	const QRIS_MODE = "QRIS NEW";

	function patch() {
		const Payment = erpnext && erpnext.PointOfSale && erpnext.PointOfSale.Payment;
		if (!Payment) return false;
		if (Payment.prototype[PATCH_FLAG]) return true;

		const proto = Payment.prototype;
		proto[PATCH_FLAG] = true;


		proto._imf_start_qris = function () {
			const doc = this.events.get_frm().doc;
			const total = cint(frappe.sys_defaults.disable_rounded_total) ? doc.grand_total : doc.rounded_total;
			const already_paid = (doc.payments || [])
				.filter((p) => p.mode_of_payment !== QRIS_MODE)
				.reduce((sum, p) => sum + flt(p.amount), 0);
			const amount = flt(total) - already_paid;

			if (amount <= 0) {
				frappe.show_alert({ message: __("Tidak ada jumlah yang perlu dibayar."), indicator: "orange" });
				return;
			}

			frappe
				.call({
					method: "imogi_finance.xendit_qris.create_qris_payment",
					args: { amount, pos_profile: doc.pos_profile },
					freeze: true,
					freeze_message: __("Membuat QR Xendit..."),
				})
				.then((r) => {
					if (!r.message || !r.message.qr_image) {
						// silence here used to look exactly like a trigger that never fired
						frappe.msgprint({
							title: __("QRIS Gagal Dibuat"),
							message: __("Xendit tidak mengembalikan kode QR. Periksa Xendit Settings, lalu coba lagi."),
							indicator: "red",
						});
						return;
					}
					this._imf_set_qris_payment_row(amount).then(() => {
						this._imf_show_qris_dialog(r.message, amount);
					});
				});
		};

		// frappe.model.set_value() on the payments row alone does not re-sum doc.paid_amount
		// - that happens in TransactionController.calculate_paid_amount() (taxes_and_totals.js),
		// which nothing here calls on its own. Skipping it left paid_amount stale and submit
		// failing with "Partial Payment ... not allowed" even though the row looked right.
		proto._imf_set_qris_payment_row = function (amount) {
			const frm = this.events.get_frm();
			let row = (frm.doc.payments || []).find((p) => p.mode_of_payment === QRIS_MODE);
			if (!row) row = frm.add_child("payments", { mode_of_payment: QRIS_MODE });
			const me = this;
			return frappe.model.set_value(row.doctype, row.name, "amount", amount).then(() => {
				if (frm.cscript && typeof frm.cscript.calculate_paid_amount === "function") {
					frm.cscript.calculate_paid_amount();
				} else {
					const total = (frm.doc.payments || []).reduce((sum, p) => sum + flt(p.amount), 0);
					frm.set_value("paid_amount", total);
				}
				me.update_totals_section();
				me.render_payment_mode_dom();
			});
		};

		// Picking a payment method should mean "pay with this one". ERPNext's own click handler only
		// highlights the row -- the amount stays wherever it was first put, and on a profile with
		// "Set Grand Total to Default Mode of Payment" that is always the default mode. So the cashier
		// picks QRIS DIRNO, the money sits on QRIS CAO, nothing is left outstanding, and QRIS NEW has
		// no amount to ask Xendit for -- which is what "the QR never appears" actually was.
		//
		// The amount follows the click only out of the untouched state: exactly one mode holding the
		// whole total. The moment the cashier has split a payment by hand, those are their numbers and
		// nothing here moves them.
		proto._imf_follow_click = function (mode_slug) {
			const frm = this.events.get_frm();
			const doc = frm.doc;
			const total = flt(
				cint(frappe.sys_defaults.disable_rounded_total) ? doc.grand_total : doc.rounded_total
			);
			const rows = doc.payments || [];
			const target = rows.find((p) => mode_key(p.mode_of_payment) === mode_slug);
			const filled = rows.filter((p) => flt(p.amount) > 0);
			if (!target || filled.length !== 1) return Promise.resolve();
			if (filled[0].name === target.name) return Promise.resolve();
			if (flt(filled[0].amount) !== total) return Promise.resolve();

			const me = this;
			return frappe.model
				.set_value(filled[0].doctype, filled[0].name, "amount", 0)
				.then(() => frappe.model.set_value(target.doctype, target.name, "amount", total))
				.then(() => {
					// same reason as _imf_set_qris_payment_row: the row alone does not re-sum paid_amount
					if (frm.cscript && typeof frm.cscript.calculate_paid_amount === "function") {
						frm.cscript.calculate_paid_amount();
					}
					me.update_totals_section();
					me.render_payment_mode_dom();
				});
		};

		proto._imf_show_qris_dialog = function (message, amount) {
			const me = this;
			const reference_id = message.reference_id;
			let stopped = false;

			const dialog = new frappe.ui.Dialog({
				title: __("Scan QRIS untuk Bayar"),
				fields: [{ fieldtype: "HTML", fieldname: "body" }],
				primary_action_label: __("Batal"),
				primary_action: () => dialog.hide(),
			});
			dialog.fields_dict.body.$wrapper.html(`
				<div class="imf-xendit-qr">
					<img src="${message.qr_image}" alt="QRIS" />
					<div class="imf-xendit-qr-amount">${format_currency(amount, "IDR")}</div>
					<div class="imf-xendit-qr-status">${__("Menunggu pembayaran...")}</div>
				</div>
			`);
			dialog.show();
			// while this is up, picking QRIS NEW again must not ask Xendit for a second QR
			me.__imf_qris_open = true;

			const stop = () => {
				stopped = true;
				me.__imf_qris_open = false;
				frappe.realtime.off("imf_xendit_qris_paid", on_paid);
			};

			const complete = () => {
				if (stopped) return;
				stop();
				dialog.hide();
				me._imf_auto_submit();
			};

			const on_paid = (data) => {
				if (data && data.reference_id === reference_id) complete();
			};
			frappe.realtime.on("imf_xendit_qris_paid", on_paid);

			const poll = () => {
				if (stopped) return;
				frappe
					.call({ method: "imogi_finance.xendit_qris.check_status", args: { reference_id } })
					.then((r) => {
						if (stopped) return;
						const status = r.message && r.message.status;
						if (status === "Paid") {
							complete();
							return;
						}
						if (status === "Failed" || status === "Expired") {
							stop();
							dialog.fields_dict.body.$wrapper
								.find(".imf-xendit-qr-status")
								.text(__("QR kedaluwarsa / gagal - coba lagi."));
							return;
						}
						setTimeout(poll, POLL_MS);
					});
			};
			setTimeout(poll, POLL_MS);

			dialog.$wrapper.on("hidden.bs.modal", () => {
				me.__imf_qris_open = false;
				stop();
			});
		};

		// Xendit already confirmed the money arrived (webhook or our own poll) - asking the
		// cashier to also click "Permanently Submit X?" is redundant friction, not a real
		// safety check, so that one confirm is answered here instead of shown. Everything
		// else about the submission (hooks included) runs through the normal path, since
		// this still calls the same events.submit_invoice() "Complete Order" itself uses.
		proto._imf_auto_submit = function () {
			const original_confirm = frappe.confirm;
			frappe.confirm = function (_message, ifyes) {
				ifyes && ifyes();
			};
			try {
				this.events.submit_invoice();
			} finally {
				frappe.confirm = original_confirm;
			}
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

	// The QR follows the payment method: the cashier picks QRIS NEW as they would pick cash, and the
	// code to scan appears.
	//
	// Bound once on the document, not on the Payment component, and it looks the component up only
	// when a click actually happens. Binding to the component meant guessing when it exists — the POS
	// bundle loads late, prepare_dom may already have run, cur_pos.payment appears later still — and
	// every one of those guesses is a way for the trigger to be missing on the night it is needed.
	// A click, by definition, happens after all of it.
	// ERPNext's sanitize_mode_of_payment, repeated here on purpose: whether a click is on the QRIS
	// row must be answerable without the Payment component, so that "not ready" can be *said* rather
	// than silently returned. Silence is what made the earlier failures impossible to tell apart.
	const mode_key = (label) =>
		String(label || "")
			.replace(/ +/g, "_")
			.replace(/[^\p{L}\p{N}_-]/gu, "")
			.replace(/^[^_a-zA-Z\p{L}]+/u, "")
			.toLowerCase();

	$(document).on("click.imf_qris", ".mode-of-payment", function () {
		if (frappe.get_route_str() !== "point-of-sale") return;
		const clicked = $(this).attr("data-mode");
		const is_qris = clicked === mode_key(QRIS_MODE);

		// idempotent, and the surest moment to know the lazily-loaded class exists
		patch();
		const payment = window.cur_pos && window.cur_pos.payment;
		if (!payment || typeof payment._imf_follow_click !== "function") {
			// only worth interrupting the cashier over when they were reaching for the QR
			if (is_qris) {
				frappe.msgprint({
					title: __("QRIS Belum Siap"),
					message: __("Halaman POS ini memuat versi lama. Muat ulang dengan Ctrl+Shift+R, lalu pilih QRIS NEW lagi."),
					indicator: "orange",
				});
			}
			return;
		}
		// a second QR for the same sale would be a second charge: one at a time
		if (is_qris && payment.__imf_qris_open) return;
		// ERPNext's own handler is on the same click and fills the amount in; let it go first, then
		// move that amount onto the mode actually chosen before anything reads it
		setTimeout(() => {
			payment._imf_follow_click(clicked).then(() => {
				if (is_qris) payment._imf_start_qris();
			});
		}, 0);
	});

	frappe.provide("imogi_finance");
	if (!document.getElementById("imf-xendit-style")) {
		const style = document.createElement("style");
		style.id = "imf-xendit-style";
		style.textContent = `
			.imf-xendit-qr { text-align: center; padding-bottom: var(--padding-md); }
			.imf-xendit-qr img { width: 260px; height: 260px; }
			.imf-xendit-qr-amount { margin-top: 10px; font-size: 20px; font-weight: 700; }
			.imf-xendit-qr-status { margin-top: 6px; color: var(--text-muted); }
		`;
		document.head.appendChild(style);
	}
})();
