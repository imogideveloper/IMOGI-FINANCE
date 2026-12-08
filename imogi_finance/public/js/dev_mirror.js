// Copyright (c) 2026, Imogi and contributors
//
// "Tarik Data Produksi" in the navbar of the dev mirror.
//
// The menu item itself is a Navbar Item row that only exists in the dev database, so production
// never renders it. This file is loaded everywhere, which is why nothing here runs on its own: it
// only defines a function the menu item calls.

frappe.provide("imogi_finance.dev_mirror");

imogi_finance.dev_mirror.open = function () {
	// No check here: `summary` refuses on anything that is not the mirror, and the server is the
	// only place that can answer that honestly.
	frappe.xcall("imogi_finance.dev_mirror.summary").then((info) => {
		if (info.running) {
			imogi_finance.dev_mirror.watch();
			return;
		}
		imogi_finance.dev_mirror.ask(info);
	});
};

imogi_finance.dev_mirror.ask = function (info) {
	const age = info.backup_age_minutes;
	const age_text =
		age === null || age === undefined
			? __("tidak ada backup")
			: age < 60
			? __("{0} menit lalu", [age])
			: __("{0} jam lalu", [Math.floor(age / 60)]);

	const dialog = new frappe.ui.Dialog({
		title: __("Tarik Data Produksi"),
		fields: [
			{
				fieldtype: "HTML",
				fieldname: "warn",
				options: `
					<div style="background:rgba(192,57,43,.08);border:1px solid rgba(192,57,43,.25);
								border-radius:8px;padding:12px 14px;margin-bottom:14px">
						<div style="font-weight:600;color:#c0392b;margin-bottom:4px">
							${__("Seluruh data di site dev ini akan diganti")}
						</div>
						<div style="font-size:12px;line-height:1.55;color:var(--text-muted)">
							${__(
								"Apa pun yang sedang diuji di sini hilang dan diganti salinan produksi. Site tidak bisa dibuka sekitar 5 menit selama proses berjalan."
							)}
						</div>
					</div>`,
			},
			{
				fieldtype: "Select",
				fieldname: "source",
				label: __("Sumber data"),
				reqd: 1,
				default: "baru",
				options: [
					{ value: "baru", label: __("Minta produksi buat backup baru (data paling mutakhir)") },
					{ value: "terakhir", label: __("Pakai backup terakhir — {0}", [age_text]) },
				],
				description: __(
					"Membuat backup baru hanya membaca database produksi; tidak ada data produksi yang berubah."
				),
			},
			{
				fieldtype: "Data",
				fieldname: "confirm",
				label: __("Ketik TARIK untuk melanjutkan"),
				reqd: 1,
			},
		],
		primary_action_label: __("Tarik Data"),
		primary_action: (values) => {
			if ((values.confirm || "").trim().toUpperCase() !== "TARIK") {
				frappe.msgprint(__("Ketik TARIK untuk melanjutkan."));
				return;
			}
			dialog.hide();
			frappe
				.xcall("imogi_finance.dev_mirror.pull", { fresh: values.source === "baru" ? 1 : 0 })
				.then(() => imogi_finance.dev_mirror.watch())
				.catch(() => {});
		},
	});

	dialog.show();
	dialog.get_primary_btn().removeClass("btn-primary").addClass("btn-danger");
};

imogi_finance.dev_mirror.watch = function () {
	const dialog = new frappe.ui.Dialog({
		title: __("Menarik data produksi"),
		fields: [{ fieldtype: "HTML", fieldname: "log" }],
		primary_action_label: __("Tutup"),
		primary_action: () => dialog.hide(),
	});
	dialog.show();

	const $log = dialog.fields_dict.log.$wrapper;
	let stopped = false;
	dialog.onhide = () => {
		stopped = true;
	};

	function paint(state) {
		const lines = (state.lines || []).map((l) => frappe.utils.escape_html(l)).join("\n");
		const head = state.done
			? `<div style="color:var(--green-600,#16794c);font-weight:600;margin-bottom:8px">${__(
					"Selesai. Muat ulang halaman untuk melihat data baru."
			  )}</div>`
			: `<div style="color:var(--text-muted);margin-bottom:8px">${__(
					"Berjalan… site akan sempat tidak bisa diakses, ini normal."
			  )}</div>`;
		$log.html(
			head +
				`<pre style="max-height:320px;overflow:auto;font-size:11.5px;line-height:1.5;
							 background:var(--control-bg,#f4f5f6);padding:10px;border-radius:7px;
							 white-space:pre-wrap">${lines || __("menunggu…")}</pre>`
		);
	}

	function tick() {
		if (stopped) return;
		frappe
			.xcall("imogi_finance.dev_mirror.progress")
			.then((state) => {
				paint(state);
				if (state.done) return;
				setTimeout(tick, 4000);
			})
			.catch(() => {
				// the web process is restarted mid-refresh, so a failed poll is expected, not an error
				$log.html(
					`<div style="color:var(--text-muted)">${__(
						"Site sedang dimuat ulang… menunggu kembali."
					)}</div>`
				);
				setTimeout(tick, 6000);
			});
	}

	paint({ lines: [] });
	tick();
};
