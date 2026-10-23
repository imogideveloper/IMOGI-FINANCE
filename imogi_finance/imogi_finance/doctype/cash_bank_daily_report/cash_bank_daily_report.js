// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

// Cash Bank Daily Report: a cash / bank account's day. Its balance as a card (opening, in, out, closing: Fluent 2's,
// as the other cards), its vouchers below (each to its document, running balance); the day read again from the
// ledger on every save while a draft. Its approver closes it.
frappe.ui.form.on("Cash Bank Daily Report", {
	setup(frm) {
		frm.set_query("account", () => ({
			filters: { company: frm.doc.company, is_group: 0, account_type: ["in", ["Bank", "Cash"]] },
		}));
		imf_whole_rupiah("Cash Bank Daily Report", "Cash Bank Daily Report Line");
		// the voucher without its "ACC-" (whole on hover)
		const voucher = frappe.meta.get_docfield("Cash Bank Daily Report Line", "voucher_no", frm.doc.name);
		if (voucher)
			voucher.formatter = (value) =>
				value ? `<span title="${frappe.utils.escape_html(value)}">${frappe.utils.escape_html(String(value).replace(/^ACC-/, ""))}</span>` : "";
		// the remark whole on hover (it comes escaped once already: not again); the amounts whole, without "Rp" (the
		// balance cards above carry it), a nil in / out left blank (as on the print)
		const remark = frappe.meta.get_docfield("Cash Bank Daily Report Line", "remark", frm.doc.name);
		if (remark)
			remark.formatter = (value) => {
				const text = frappe.utils.escape_html($("<textarea>").html(value || "").text());
				return text ? `<span title="${text}">${text}</span>` : "";
			};
		for (const fieldname of ["inflow", "outflow", "balance"]) {
			const df = frappe.meta.get_docfield("Cash Bank Daily Report Line", fieldname, frm.doc.name);
			if (df)
				df.formatter = (value) =>
					flt(value) || fieldname === "balance" ? `<div style="text-align: right">${format_number(Math.round(flt(value)), null, 0)}</div>` : "";
		}
	},
	onload(frm) {
		if (frm.is_new() && !frm.doc.company) frm.set_value("company", frappe.defaults.get_user_default("Company"));
		const df = frm.fields_dict.approved_on?.df;
		if (df) Object.assign(df, { hide_timezone: 1, description: "" });
	},
	refresh(frm) {
		imf_number_title(frm, `${(frm.doc.account || "").replace(/ - [^-]+$/, "")} · ${frappe.datetime.str_to_user(frm.doc.report_date)}`);
		imf_cbr_summary(frm);
		imf_cbr_fit(frm);
		// printed once closed (the server refuses it before): the print icon and menu item hidden till then
		setTimeout(() => {
			const closed = frm.doc.status === "Closed";
			frm.page.wrapper.find(".page-actions .icon-btn:has(use[href='#icon-printer'])").toggleClass("hidden", !closed);
			frm.page.menu.find("a.dropdown-item").filter((_, el) => el.textContent.trim().startsWith(__("Print"))).closest("li").toggleClass("hidden", !closed);
		}, 0);
		if (frm.doc.docstatus === 0 && !frm.is_new()) {
			frm.add_custom_button(__("Refresh"), () => frm.save());
		}
		if (frm.doc.docstatus === 1 && frm.doc.status === "Pending Approval" && frm.doc.approver === frappe.session.user) {
			frm.page.set_primary_action(__("Approve"), () =>
				frappe.confirm(__("Approve and close {0}?", [frappe.datetime.str_to_user(frm.doc.report_date)]), () =>
					frm.call("approve").then(() => frm.reload_doc())
				)
			);
		}
	},
});

function imf_cbr_summary(frm) {
	const field = frm.fields_dict.summary_html;
	if (!field) return;
	if (frm.is_new()) {
		field.$wrapper.html(`<div class="text-muted">${__("Save to read the day from the ledger.")}</div>`);
		return;
	}
	const money = (value) => format_currency(Math.round(flt(value)), frappe.boot.sysdefaults.currency, 0);
	const count = (frm.doc.lines || []).length;
	const cell = (label, value, cls = "") => `<div class="imf-cbr-cell ${cls}"><div class="imf-cbr-label">${label}</div><div class="imf-cbr-value">${value}</div></div>`;
	field.$wrapper.html(`<div class="imf-cbr">
		${cell(__("Opening"), money(frm.doc.opening_balance))}
		<div class="imf-cbr-op">+</div>
		${cell(__("In"), money(frm.doc.inflow), "imf-cbr-in")}
		<div class="imf-cbr-op">−</div>
		${cell(__("Out"), money(frm.doc.outflow), "imf-cbr-out")}
		<div class="imf-cbr-op">=</div>
		${cell(__("Closing"), money(frm.doc.closing_balance), "imf-cbr-close")}
	</div>
	<div class="imf-cbr-note">${count === 1 ? __("1 voucher on this day") : __("{0} vouchers on this day", [count])}</div>`);
	if (!document.getElementById("imf-cbr-styles")) {
		$(`<style id="imf-cbr-styles">
			.imf-cbr { display: flex; align-items: stretch; gap: 6px; font-variant-numeric: tabular-nums; white-space: nowrap; }
			.imf-cbr-cell { flex: 1 1 auto; min-width: 0; padding: 10px 14px; background: var(--fg-color); border: 1px solid var(--border-color);
				border-radius: 8px; box-shadow: 0 1px 2px rgba(0, 0, 0, 0.06); }
			.imf-cbr-label { font-size: var(--text-sm); color: var(--text-muted); }
			.imf-cbr-value { font-size: 17px; font-weight: 600; color: var(--heading-color); margin-top: 2px; }
			.imf-cbr-in .imf-cbr-value { color: var(--green-700, #15803d); }
			.imf-cbr-out .imf-cbr-value { color: var(--red-600, #dc2626); }
			.imf-cbr-close { background: var(--at-sidebar-active-bg, var(--bg-blue)); }
			.imf-cbr-op { align-self: center; font-size: 18px; color: var(--text-muted); }
			.imf-cbr-note { margin-top: 8px; font-size: var(--text-sm); color: var(--text-muted); }
		</style>`).appendTo(document.head);
	}
}


// the vouchers' columns as wide as what they hold (the voucher, the amounts: billions on a bank, millions on a cash
// box), the room left to From / To and Remark by what they hold; short of room, those two give (whole on hover)
const IMF_CBR_COLUMNS = ["voucher_no", "party", "remark", "inflow", "outflow", "balance"];

function imf_cbr_fit(frm) {
	const grid = frm.fields_dict.lines?.grid;
	if (!grid) return;
	const wrapper = grid.wrapper.get(0);
	if (!wrapper.imf_fit_observer) {
		wrapper.imf_fit_observer = new ResizeObserver(frappe.utils.debounce(() => imf_cbr_fit_now(wrapper), 50));
		wrapper.imf_fit_observer.observe(wrapper);
	}
	setTimeout(() => imf_cbr_fit_now(wrapper), 0);
}

function imf_cbr_fit_now(wrapper) {
	const rows = [...wrapper.querySelectorAll(".grid-heading-row .data-row, .grid-body .data-row")];
	const head = rows[0];
	if (!head?.offsetParent) return;
	// (measured by a probe in the cell itself: its font, weight and letter spacing as shown)
	const need = {};
	for (const fieldname of IMF_CBR_COLUMNS) {
		let widest = 0;
		for (const row of rows) {
			const col = row.querySelector(`:scope > .col[data-fieldname="${fieldname}"]`);
			if (!col) continue;
			const area = col.querySelector(".static-area") || col;
			const probe = document.createElement("span");
			probe.style.cssText = "position: absolute; visibility: hidden; white-space: nowrap; width: auto;";
			probe.textContent = area.textContent.trim();
			area.appendChild(probe);
			widest = Math.max(widest, probe.getBoundingClientRect().width);
			probe.remove();
		}
		need[fieldname] = Math.ceil(widest) + 16 + 3;
	}
	const fixed = [...head.children].filter((el) => !IMF_CBR_COLUMNS.includes(el.dataset.fieldname) && el.offsetParent);
	const room = head.getBoundingClientRect().width - fixed.reduce((sum, el) => sum + el.getBoundingClientRect().width, 0);
	const flexible = ["party", "remark"];
	const flexible_need = need.party + need.remark;
	const left = room - IMF_CBR_COLUMNS.reduce((sum, fieldname) => sum + need[fieldname], 0);
	for (const fieldname of IMF_CBR_COLUMNS) {
		const width = flexible.includes(fieldname) ? Math.max(60, need[fieldname] + (left * need[fieldname]) / flexible_need) : need[fieldname];
		for (const row of rows) {
			const col = row.querySelector(`:scope > .col[data-fieldname="${fieldname}"]`);
			if (!col) continue;
			col.style.setProperty("flex", `0 0 ${Math.floor(width)}px`, "important");
			col.style.setProperty("max-width", `${Math.floor(width)}px`, "important");
		}
	}
}
