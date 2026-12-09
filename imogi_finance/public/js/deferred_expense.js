// The Deferred Expense of an Expense Request / Purchase Invoice / Payment Voucher (loaded by doctype_js for each): a line ticked
// Deferred in the Items grid (its account must be in Deferred Expense Settings, else untick it), the request's /
// invoice's Deferred Expense section shown with its start and months (filled the first time: the first of its
// date's month, the account's default) and the schedule of each deferred line (its prepaid account, its monthly amount, its months).
// The server sets it all again on save (expense_request.set_deferral / deferred_expense.set_prepaid_accounts /
// administrative_payment_voucher.set_deferral).
(() => {
	const SETUP = {
		"Expense Request": { child: "Expense Request Item", tick: "is_deferred", prepaid: "prepaid_account", date: "request_date", account: "expense_account" },
		"Purchase Invoice": { child: "Purchase Invoice Item", tick: "enable_deferred_expense", prepaid: "deferred_expense_account", date: "posting_date", account: "expense_account" },
		"Administrative Payment Voucher": { child: "Administrative Payment Voucher Item", tick: "is_deferred", prepaid: "prepaid_account", date: "posting_date", account: "account" },
	};
	const METHOD = "imogi_finance.imogi_finance.doctype.deferred_expense_settings.deferred_expense_settings.get_deferrable";
	const short = (account) => String(account || "").replace(/ - [^-]+$/, "").replace(/^[\d.]+ - /, "");

	// Fetched once per page load (refetch needs a reload - same staleness window every other
	// cached lookup in this file already accepts). 0: unset, every month's own last day, as before.
	let posting_day_cache = null;
	async function get_posting_day() {
		if (posting_day_cache === null) {
			posting_day_cache = await frappe.xcall(
				"imogi_finance.imogi_finance.doctype.deferred_expense_settings.deferred_expense_settings.get_posting_day"
			);
		}
		return posting_day_cache;
	}

	// A month's booking date: Deferred Expense Settings' own Posting Day (clamped to that month's
	// real last day, for a short month like February) - matching the real booking now, Payment
	// Voucher's own (deferred_expense.book_voucher_months) and Purchase Invoice's (ERPNext's
	// Process Deferred Accounting, patched by deferred_expense_posting_day.py) alike - or that
	// month's last day itself when Posting Day is unset, as this always showed before either did.
	function month_posting_date(first, posting_day) {
		const month_start = moment(first).startOf("month");
		if (!posting_day) return month_start.clone().endOf("month").format("YYYY-MM-DD");
		return month_start.date(Math.min(posting_day, month_start.daysInMonth())).format("YYYY-MM-DD");
	}

	for (const [doctype, conf] of Object.entries(SETUP)) {
		if (frappe._imf_deferred?.[doctype]) continue;
		(frappe._imf_deferred ||= {})[doctype] = true;
		frappe.ui.form.on(doctype, {
			refresh: render,
			deferred_start_date: render,
			deferred_periods: render,
		});
		frappe.ui.form.on(conf.child, {
			[conf.tick]: (frm, cdt, cdn) => ticked(frm, cdt, cdn, conf),
			[conf.account](frm, cdt, cdn) {
				if (locals[cdt][cdn][conf.tick]) ticked(frm, cdt, cdn, conf);
			},
			amount: render,
			discount_amount: render,
			rate: render,
			items_remove: render,
		});
	}

	async function ticked(frm, cdt, cdn, conf) {
		const row = locals[cdt][cdn];
		// No account chosen yet (ticking it before picking a row's Expense Account, or the
		// account field's own change handler firing on a row that was just added): nothing to
		// check against Deferred Expense Settings yet, so let it stay ticked - this same check
		// runs again (see conf.account's own handler above) the moment an account is chosen,
		// which is the only point an un-deferrable account can actually be known.
		if (row[conf.tick] && row[conf.account]) {
			const deferral = await frappe.xcall(METHOD, { expense_account: row[conf.account] });
			if (!deferral) {
				frappe.show_alert({
					message: __("{0} cannot be deferred: add it to Deferred Expense Settings.", [short(row[conf.account]) || __("This line's account")]),
					indicator: "orange",
				});
				await frappe.model.set_value(cdt, cdn, conf.tick, 0);
			} else {
				if (row[conf.prepaid] !== deferral.prepaid_account) await frappe.model.set_value(cdt, cdn, conf.prepaid, deferral.prepaid_account);
				// the section's first values: the document's date, the account's months
				if (!frm.doc.deferred_start_date)
					await frm.set_value("deferred_start_date", frappe.datetime.month_start(frm.doc[conf.date] || frappe.datetime.get_today()));
				if (!cint(frm.doc.deferred_periods)) await frm.set_value("deferred_periods", deferral.default_periods);
			}
		}
		frm.layout.refresh_dependency();
		render(frm);
	}

	// the months of each deferred line: planned from the document (its start, months, the line's amount: the last
	// month the rest), each with what the ledger has booked for it (a submitted document's: get_booked)
	function schedule(frm, conf, booked, posting_day) {
		const months = cint(frm.doc.deferred_periods);
		const start = frm.doc.deferred_start_date;
		const today = frappe.datetime.get_today();
		const submitted = frm.doc.docstatus === 1;
		return (frm.doc.items || [])
			.filter((row) => row[conf.tick])
			.map((row) => {
				const total = flt(row.net_amount || row.base_net_amount || flt(row.amount) - flt(row.discount_amount));
				const share = flt(total / months, 2);
				const entries = booked?.[row.name] || [];
				let planned = 0;
				const list = [...Array(months).keys()].map((index) => {
					const first = frappe.datetime.add_months(start, index);
					const date = month_posting_date(first, posting_day);
					const amount = index === months - 1 ? flt(total - planned, 2) : share;
					planned += amount;
					const key = date.slice(0, 7);
					const done = entries.filter((entry) => entry.month === key);
					const status = done.length ? "Booked" : !submitted ? "Planned" : date < today ? "Due" : "Upcoming";
					return { no: index + 1, first, date, amount, done, status };
				});
				return { row, total, list, booked: list.filter((month) => month.done.length).length };
			});
	}

	async function load_booked(frm) {
		frm._imf_booked = null;
		if (frm.doc.docstatus !== 1 || !(frm.doc.items || []).some((row) => row[SETUP[frm.doctype].tick])) return;
		frm._imf_booked = await frappe.xcall("imogi_finance.deferred_expense.get_booked", { doctype: frm.doctype, name: frm.doc.name });
	}

	async function render(frm) {
		const conf = SETUP[frm.doctype];
		if (!conf) return;
		styles();
		// (the ledger once per load of the form; the plan follows every edit)
		if (frm._imf_booked_for !== `${frm.doc.name}:${frm.doc.modified}:${frm.doc.docstatus}`) {
			frm._imf_booked_for = `${frm.doc.name}:${frm.doc.modified}:${frm.doc.docstatus}`;
			await load_booked(frm);
		}
		const summary = frm.fields_dict.deferred_summary;
		const tab = frm.fields_dict.deferred_schedule;
		const months = cint(frm.doc.deferred_periods);
		if (!months || !frm.doc.deferred_start_date || !(frm.doc.items || []).some((row) => row[conf.tick])) {
			summary?.$wrapper.html("");
			tab?.$wrapper.html("");
			return;
		}
		const posting_day = await get_posting_day();
		const lines = schedule(frm, conf, frm._imf_booked, posting_day);
		const money = (value) => format_currency(Math.round(value), frappe.boot.sysdefaults.currency, 0);
		const end = frappe.datetime.add_days(frappe.datetime.add_months(frm.doc.deferred_start_date, months), -1);
		const period = `${moment(frm.doc.deferred_start_date).format("MMM YYYY")} – ${moment(end).format("MMM YYYY")}`;
		const per_month = lines.reduce((sum, line) => sum + line.total / months, 0);
		// Details: a card (Fluent 2's, as Budget Control Settings'): what is expensed each month (all its lines), its
		// period, and the way to its schedule
		summary?.$wrapper.html(`<div class="imf-def">
			<div class="imf-def-head">
				<span class="imf-def-icon">${frappe.utils.icon("calendar", "md")}</span>
				<div class="imf-def-titles">
					<div class="imf-def-title">${__("Monthly expense")}</div>
					<div class="imf-def-caption">${period} · ${__("{0} months", [months])}</div>
				</div>
			</div>
			<div class="imf-def-value">${money(per_month)}<span class="imf-def-unit">${__("/ month")}</span></div>
			<div class="imf-def-foot"><a class="imf-def-open">${__("View schedule")} ${frappe.utils.icon("right", "xs")}</a></div>
		</div>`);
		summary?.$wrapper.find(".imf-def-open").on("click", () => {
			// (the tab itself: scrolling to its field would outline it for a moment, as if something were wrong)
			const tab = (frm.layout.tabs || []).find((tab) => tab.df?.fieldname === "deferred_tab");
			if (tab?.set_active) tab.set_active();
			else frm.scroll_to_field("deferred_schedule");
			window.scrollTo({ top: 0 });
		});
		// the Deferred tab: each line's months (the current one marked), their journal date (planned in gray),
		// amount, status and journal (a month booked on the invoice itself: its General Ledger), its progress and
		// what is left; the months' totals of all its lines first when more than one; a draft's note
		tab?.$wrapper.html(schedule_html(frm, conf, lines, months, money, posting_day));
	}

	function schedule_html(frm, conf, lines, months, money, posting_day) {
		const esc = frappe.utils.escape_html;
		const today = frappe.datetime.get_today();
		const this_month = today.slice(0, 7);
		const pill = { Booked: "green", Due: "orange", Upcoming: "gray", Planned: "gray" };
		const title = {
			Due: __("Ended: booked by the monthly run at the start of the next month"),
			Upcoming: __("Not ended yet"),
			Planned: __("Booked once submitted, month by month"),
		};
		const ledger = (entry) => {
			const filters = {
				company: frm.doc.company,
				from_date: entry.posting_date,
				to_date: entry.posting_date,
				voucher_no: entry.voucher,
				group_by: "Group by Voucher (Consolidated)",
			};
			return `/desk/query-report/General Ledger?${new URLSearchParams(filters)}`;
		};
		const link = (entry) =>
			entry.journal
				? `<a href="/desk/journal-entry/${encodeURIComponent(entry.journal)}" title="${esc(entry.journal)}">${esc(entry.journal.replace(/^ACC-/, ""))}</a>`
				: `<a href="${ledger(entry)}" title="${esc(__("Booked on the invoice itself: its General Ledger"))}">${__("General Ledger")}</a>`;
		const booked_amount = (month) => month.done.reduce((sum, entry) => sum + flt(entry.amount), 0);
		const note =
			frm.doc.docstatus === 0
				? `<div class="imf-defs-note">${frappe.utils.icon("info", "sm")} ${
						posting_day
							? __("A plan: once submitted, each month is booked by itself on Posting Day {0} (a journal dated that day).", [posting_day])
							: __("A plan: once submitted, each month is booked by itself at the month's end (a journal dated its last day).")
				  }</div>`
				: "";
		// all its lines' months together (more than one line)
		const totals =
			lines.length > 1
				? `<div class="imf-defs">
					<div class="imf-defs-head"><span class="imf-defs-account">${__("All lines")}</span>
						<span class="text-muted">${__("{0} lines", [lines.length])} · ${money(lines.reduce((sum, line) => sum + line.total, 0))}</span></div>
					<table class="imf-defs-table">
						<thead><tr><th>${__("No.")}</th><th>${__("Month")}</th><th class="imf-defs-num">${__("Amount")}</th><th>${__("Booked")}</th></tr></thead>
						<tbody>${lines[0].list
							.map((month, index) => {
								const all = lines.map((line) => line.list[index]);
								const amount = all.reduce((sum, item) => sum + (item.done.length ? booked_amount(item) : item.amount), 0);
								const done = all.filter((item) => item.done.length).length;
								const now = month.first.slice(0, 7) === this_month;
								return `<tr class="${now ? "imf-defs-now" : ""}"><td>${month.no}</td>
									<td>${moment(month.first).format("MMM YYYY")}${now ? ` <span class="imf-defs-tag">${__("this month")}</span>` : ""}</td>
									<td class="imf-defs-num">${money(amount)}</td>
									<td><span class="indicator-pill ${done === lines.length ? "green" : done ? "orange" : "gray"}">${done} / ${lines.length}</span></td></tr>`;
							})
							.join("")}</tbody>
					</table>
				</div>`
				: "";
		const sections = lines
			.map((line) => {
				const booked_total = line.list.reduce((sum, month) => sum + booked_amount(month), 0);
				const next = line.list.find((month) => !month.done.length);
				const percent = Math.round((line.booked / months) * 100);
				const rows = line.list
					.map((month) => {
						const now = month.first.slice(0, 7) === this_month;
						const date = month.done[0]?.posting_date || month.date;
						return `<tr class="${now ? "imf-defs-now" : ""}">
							<td>${month.no}</td>
							<td>${moment(month.first).format("MMM YYYY")}${now ? ` <span class="imf-defs-tag">${__("this month")}</span>` : ""}</td>
							<td class="${month.done.length ? "" : "imf-defs-planned"}" title="${month.done.length ? __("Its journal's date") : __("Planned: the month's last day")}">${frappe.datetime.str_to_user(date)}</td>
							<td class="imf-defs-num ${month.done.length ? "" : "imf-defs-planned"}">${money(month.done.length ? booked_amount(month) : month.amount)}</td>
							<td><span class="indicator-pill ${pill[month.status]}" title="${title[month.status] || ""}">${__(month.status)}</span></td>
							<td>${month.done.map(link).join(", ")}</td>
						</tr>`;
					})
					.join("");
				return `<div class="imf-defs">
					<div class="imf-defs-head">
						<span class="imf-defs-account" title="${esc(line.row[conf.account] || "")}">${esc(short(line.row[conf.account]))}</span>
						<span class="text-muted" title="${esc(line.row[conf.prepaid] || "")}">${__("from {0}", [esc(short(line.row[conf.prepaid]) || "—")])} · ${money(line.total)}</span>
					</div>
					<div class="imf-defs-bar" title="${__("{0} of {1} months booked", [line.booked, months])}"><span style="width: ${percent}%"></span></div>
					<table class="imf-defs-table">
						<thead><tr><th>${__("No.")}</th><th>${__("Month")}</th><th>${__("Journal Date")}</th><th class="imf-defs-num">${__("Amount")}</th><th>${__("Status")}</th><th>${__("Journal")}</th></tr></thead>
						<tbody>${rows}</tbody>
					</table>
					<div class="imf-defs-foot">
						<span><b>${__("{0} of {1} months", [line.booked, months])}</b> · ${__("{0} booked", [money(booked_total)])} · ${__("{0} left", [money(line.total - booked_total)])}</span>
						${next ? `<span class="text-muted">${__("next")} ${frappe.datetime.str_to_user(next.date)}</span>` : `<span class="imf-defs-complete">${__("complete")}</span>`}
					</div>
				</div>`;
			})
			.join("");
		return note + totals + sections;
	}

	function styles() {
		if (document.getElementById("imf-def-styles")) return;
		$(`<style id="imf-def-styles">
			.imf-def { font-variant-numeric: tabular-nums; background: var(--fg-color); border: 1px solid var(--border-color);
				border-radius: 8px; box-shadow: 0 1px 2px rgba(0, 0, 0, 0.06); white-space: nowrap; }
			.imf-def .icon { margin: 0 !important; }
			.imf-def-head { display: flex; align-items: center; gap: 12px; padding: 14px 16px 0; }
			.imf-def-icon { flex: none; width: 32px; height: 32px; display: inline-flex; align-items: center; justify-content: center;
				border-radius: 8px; background: var(--at-sidebar-active-bg, var(--subtle-fg)); color: var(--blue-600, #2563eb); }
			.imf-def-icon .icon { stroke: currentColor; }
			.imf-def-titles { min-width: 0; }
			.imf-def-title { font-weight: 600; color: var(--heading-color); }
			.imf-def-caption { font-size: var(--text-sm); color: var(--text-muted); margin-top: 1px; }
			.imf-def-value { padding: 12px 16px 14px 60px; font-size: 22px; font-weight: 600; color: var(--heading-color); line-height: 1.2; }
			.imf-def-unit { margin-left: 6px; font-size: var(--text-sm); font-weight: 400; color: var(--text-muted); }
			.imf-def-foot { border-top: 1px solid var(--border-color); padding: 10px 16px 12px 60px; }
			.imf-def-open { cursor: pointer; display: inline-flex; align-items: center; gap: 4px; font-weight: 500; color: var(--blue-600, #2563eb); }
			.imf-def-open:hover { text-decoration: underline; }
			.imf-def-open .icon { stroke: currentColor; }
			.imf-defs { margin-bottom: 24px; }
			.imf-defs-head { display: flex; gap: 12px; align-items: baseline; margin-bottom: 8px; white-space: nowrap; }
			.imf-defs-account { font-weight: 600; color: var(--heading-color); }
			.imf-defs-head .icon { margin: 0; vertical-align: -1px; }
			/* (a grid: its columns ruled, its frame round) */
			.imf-defs-table { width: 100%; border-collapse: separate; border-spacing: 0; font-variant-numeric: tabular-nums;
				border: 1px solid var(--border-color); border-radius: 8px; overflow: hidden; }
			.imf-defs-table :is(th, td) { padding: 6px 10px; border-bottom: 1px solid var(--border-color); white-space: nowrap; text-align: left; }
			.imf-defs-table :is(th, td) + :is(th, td) { border-left: 1px solid var(--border-color); }
			.imf-defs-table tbody tr:last-child td { border-bottom: none; }
			.imf-defs-table th { color: var(--text-muted); font-weight: 500; font-size: var(--text-sm); background: var(--at-sidebar-active-bg, var(--subtle-fg)); }
			.imf-defs-table tbody tr:hover td { background: var(--bg-blue); }
			.imf-defs-table tfoot td { font-weight: 600; color: var(--heading-color); border-bottom: none; }
			.imf-defs-table .imf-defs-num { text-align: right; }
			.imf-defs-note { display: flex; align-items: center; gap: 6px; color: var(--text-muted); margin-bottom: 16px; }
			.imf-defs-note .icon { margin: 0; }
			.imf-defs-bar { height: 4px; border-radius: 999px; background: var(--subtle-fg); margin: 2px 0 10px; overflow: hidden; }
			.imf-defs-bar > span { display: block; height: 100%; background: var(--green-500, #22c55e); border-radius: 999px; }
			/* (lighter than --text-muted, which is hardly lighter than the text here) */
			.imf-defs-planned { color: var(--gray-500, #9ca3af) !important; }
			.imf-defs-table tr.imf-defs-now td { background: var(--bg-blue); }
			/* (solid: the row behind it is tinted the light blue a light pill would have) */
			.imf-defs-tag { display: inline-flex; align-items: center; margin-left: 8px; padding: 0 8px; height: 18px; border-radius: 999px;
				background: var(--blue-600, #2563eb); color: #fff; font-size: 11px; font-weight: 500; letter-spacing: 0.2px; vertical-align: 1px; }
			.imf-defs-foot { display: flex; justify-content: space-between; gap: 16px; padding: 8px 10px 0; white-space: nowrap; font-size: var(--text-sm); color: var(--text-color); }
			.imf-defs-complete { color: var(--green-700, #15803d); }
		</style>`).appendTo(document.head);
	}
})();
