// Copyright (c) 2026, Imogi and contributors

frappe.ui.form.on("IMOGI Approval Notification", {
	send_test_button(frm) {
		// a test that only queues proves nothing, so this one is sent on the spot and the
		// result is reported either way
		frappe.call({
			method: "imogi_finance.approval_email.send_test",
			args: { recipient: frm.doc.test_recipient },
			freeze: true,
			freeze_message: __("Mengirim..."),
		}).then((r) => {
			if (r && r.message) {
				frappe.msgprint({
					title: __("Terkirim"),
					message: __("Email uji dikirim ke {0}.", [r.message]),
					indicator: "green",
				});
			}
		});
	},
});
