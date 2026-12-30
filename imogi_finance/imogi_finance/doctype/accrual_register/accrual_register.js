// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

// Accrual Register: an estimated expense, booked by its own journal or registered from one posted before (its expense line
// chosen from a list, which sets the date, cost center, account and amount). The service month is any day of it.
frappe.ui.form.on("Accrual Register", {
	setup(frm) {
		const own = (filters) => () => ({ filters: { company: frm.doc.company, is_group: 0, ...filters } });
		frm.set_query("accrual_type", () => ({ filters: { enabled: 1, ...(frm.doc.company ? { company: frm.doc.company } : {}) } }));
		frm.set_query("cost_center", own({}));
		frm.set_query("expense_account", own({ root_type: "Expense" }));
		frm.set_query("accrued_account", own({ root_type: "Liability", account_type: ["!=", "Payable"] }));
	},
	onload(frm) {
		if (frm.is_new() && !frm.doc.company) frm.set_value("company", frappe.defaults.get_user_default("Company"));
		// (this month: most are accrued as it closes)
		if (frm.is_new() && !frm.doc.service_from && !frm.doc.service_to) frm.set_value(imf_accrual_month());
	},
	refresh(frm) {
		// what is left of it and its journal are there from the start, empty until it is submitted (user 2026-12-30)
		frm.doc.reserved_amount = flt(frm.doc.reserved_amount);
		imogi_finance.keep_empty_fields(frm, ["journal_entry"]);
		for (const fieldname of ["reserved_amount", "journal_entry"]) frm.refresh_field(fieldname);
		imf_accrual_service(frm);
		const colour = { Open: "orange", "Partially Settled": "blue", Cleared: "green", Released: "purple", Closed: "green", Cancelled: "red" };
		if (frm.doc.docstatus && frm.doc.status) frm.page.set_indicator(__(frm.doc.status), colour[frm.doc.status] || "gray");
		imf_accrual_history(frm);
		if (frm.doc.journal_entry && frm.doc.docstatus) {
			frm.add_custom_button(__("General Ledger"), () =>
				frappe.set_route("query-report", "General Ledger", {
					company: frm.doc.company,
					voucher_no: frm.doc.journal_entry,
					from_date: frm.doc.posting_date,
					to_date: frm.doc.posting_date,
				})
			);
		}
		// what is no longer owed of it: taken back without a bill, once approved
		if (frm.doc.docstatus === 1 && flt(frm.doc.outstanding_accrual) > 0 && frappe.model.can_create("Accrual Release Request")) {
			const { name } = frm.doc;
			// (turned off in Accrual Settings, or for its type: no button)
			Promise.all([
				frappe.db.get_value("Accrual Settings", { company: frm.doc.company }, ["enabled", "allow_release"]),
				frappe.db.get_value("Accrual Type", frm.doc.accrual_type, "allow_release"),
			]).then(([{ message: of }, { message: kind }]) => {
				if (frm.doc.name !== name || !cint(of?.enabled) || !cint(of?.allow_release) || !cint(kind?.allow_release)) return;
				frm.remove_custom_button(__("Release"), __("Create"));
				frm.add_custom_button(__("Release"), () => frappe.new_doc("Accrual Release Request", { accrual_register: name }), __("Create"));
			});
		}
		// the estimate itself corrected, booked at once
		if (frm.doc.docstatus === 1 && flt(frm.doc.outstanding_accrual) > 0 && frappe.user.has_role("Accounts Manager")) {
			frm.add_custom_button(__("Adjustment"), () => imf_accrual_adjust(frm), __("Create"));
		}
		if (frm.doc.docstatus === 0 && frm.doc.method === "Existing Journal Entry") {
			frm.add_custom_button(__("Choose Journal Line"), () => imf_accrual_lines(frm));
		}
	},
	// a branch's expenses are on a cost center of its own: either one gives the other
	branch: (frm) => imf_accrual_counterpart(frm, "branch", "cost_center"),
	cost_center: (frm) => imf_accrual_counterpart(frm, "cost_center", "branch"),
	accrual_type(frm) {
		if (!frm.doc.accrual_type) return imf_accrual_service(frm);
		frappe.db.get_doc("Accrual Type", frm.doc.accrual_type).then((kind) => {
			frm.set_value({ company: kind.company, accrued_account: kind.accrued_account, supplier: frm.doc.supplier || kind.default_supplier });
			if (frm.doc.method === "New Journal Entry") frm.set_value("expense_account", kind.expense_account);
			imf_accrual_service(frm, kind);
		});
	},
	method(frm) {
		frm.set_value({ journal_entry: null, journal_entry_row: null });
		frm.refresh();
		if (frm.doc.method === "Existing Journal Entry" && frm.doc.accrual_type) imf_accrual_lines(frm);
	},
	// another start: to the end of its month, unless another end was given
	service_from(frm) {
		const { service_from: from, service_to: to } = frm.doc;
		if (from && (!to || to < from || to === imf_accrual_month(to).service_to)) frm.set_value("service_to", imf_accrual_month(from).service_to);
	},
});

async function imf_accrual_counterpart(frm, from, to) {
	if (!frm.doc[from] || frm._imf_filling || frm.doc.docstatus) return;
	const { [to]: found } = await frappe.xcall("imogi_finance.accrual.counterpart", { [from]: frm.doc[from] });
	if (found && found !== frm.doc[to]) {
		frm._imf_filling = true;
		await frm.set_value(to, found);
		frm._imf_filling = false;
	}
}

// the month a day is in, from its first to its last
function imf_accrual_month(day) {
	const of = day ? moment(day) : moment();
	return { service_from: of.clone().startOf("month").format("YYYY-MM-DD"), service_to: of.clone().endOf("month").format("YYYY-MM-DD") };
}

// the service reference, supplier and month: required when the type asks for them
function imf_accrual_service(frm, kind) {
	const apply = (k) => {
		frm.toggle_reqd("service_reference", !!k?.service_reference_required);
		frm.toggle_reqd("supplier", !!k?.supplier_required);
		// (no type chosen yet: as most of them)
		frm.toggle_reqd(["service_from", "service_to"], !k || !!k.service_period_required);
		// (the red edge of a form before, whose type asked for it)
		for (const fieldname of ["service_reference", "supplier"]) {
			const { df, $wrapper } = frm.fields_dict[fieldname];
			if (!df.reqd) $wrapper.removeClass("has-error").find(".has-error").removeClass("has-error");
		}
		// (its asterisk came after the label column was measured)
		frm._at_label_schedule?.();
	};
	if (kind || !frm.doc.accrual_type) return apply(kind);
	frappe.db.get_value("Accrual Type", frm.doc.accrual_type, ["service_reference_required", "supplier_required", "service_period_required"]).then((r) => {
		const found = r.message || {};
		apply({ ...found, service_reference_required: cint(found.service_reference_required), supplier_required: cint(found.supplier_required), service_period_required: cint(found.service_period_required) });
	});
}

// the posted journals' expense lines of this type, not registered yet: one chosen
function imf_accrual_lines(frm) {
	if (!frm.doc.accrual_type) return frappe.msgprint(__("Choose the Accrual Type first."));
	const esc = frappe.utils.escape_html;
	const dialog = new frappe.ui.Dialog({
		title: __("Journal lines not registered yet"),
		size: "large",
		fields: [
			{ fieldname: "from_date", fieldtype: "Date", label: __("From"), onchange: () => load() },
			{ fieldtype: "Column Break" },
			{ fieldname: "to_date", fieldtype: "Date", label: __("To"), onchange: () => load() },
			{ fieldtype: "Section Break" },
			{ fieldname: "lines", fieldtype: "HTML" },
		],
	});
	let rows = [];
	const load = () =>
		frappe
			.xcall("imogi_finance.accrual.unregistered_lines", {
				accrual_type: frm.doc.accrual_type,
				from_date: dialog.get_value("from_date"),
				to_date: dialog.get_value("to_date"),
			})
			.then((found) => {
				rows = found;
				dialog.fields_dict.lines.$wrapper.html(
					rows.length
						? `<div style="max-height: 380px; overflow: auto"><table class="table table-hover" style="margin: 0">
							<thead><tr><th>${__("Date")}</th><th>${__("Journal Entry")}</th><th>${__("Cost Center")}</th><th>${__("Remark")}</th><th class="text-right">${__("Amount")}</th></tr></thead>
							<tbody>${rows
								.map(
									(r, i) => `<tr data-row="${i}" tabindex="0" style="cursor: pointer"><td>${frappe.datetime.str_to_user(r.posting_date)}</td><td>${esc(r.journal_entry)}</td>
									<td>${esc(r.cost_center || "")}</td><td>${esc((r.remark || "").slice(0, 80))}</td><td class="text-right">${format_number(r.debit, null, 0)}</td></tr>`
								)
								.join("")}</tbody></table></div>`
						: `<p class="text-muted">${__("No posted journal of this type's accounts is left to register.")}</p>`
				);
			});
	const choose = (el) => {
		const line = rows[cint(el.dataset.row)];
		dialog.hide();
		frm.set_value({
			journal_entry: line.journal_entry,
			journal_entry_row: line.row_name,
			posting_date: line.posting_date,
			...imf_accrual_month(line.posting_date),
			cost_center: line.cost_center,
			amount: line.debit,
			remarks: frm.doc.remarks || line.remark,
		});
	};
	dialog.fields_dict.lines.$wrapper.on("click", "tr[data-row]", (e) => choose(e.currentTarget));
	dialog.fields_dict.lines.$wrapper.on("keydown", "tr[data-row]", (e) => e.key === "Enter" && choose(e.currentTarget));
	dialog.show();
	load();
}

// raised or lowered by an amount: said as the estimate it will be, before it is booked
function imf_accrual_adjust(frm) {
	const now = flt(frm.doc.amount) + flt(frm.doc.adjustment_amount);
	const money = (value) => format_currency(value, frappe.get_doc(":Company", frm.doc.company)?.default_currency, 0);
	const say = () => {
		const by = flt(dialog.get_value("amount")) * (dialog.get_value("direction") === "Decrease" ? -1 : 1);
		dialog.fields_dict.result.$wrapper.html(
			`<p class="text-muted" style="margin: 0">${__("Estimasi sekarang {0}, jadi {1}.", [money(now), `<b>${money(now + by)}</b>`])}</p>`
		);
	};
	const dialog = new frappe.ui.Dialog({
		title: __("Adjust Accrual"),
		fields: [
			{ fieldname: "direction", fieldtype: "Select", label: __("Direction"), options: [{ value: "Increase", label: __("Increase") }, { value: "Decrease", label: __("Decrease") }], default: "Increase", reqd: 1, onchange: () => say() },
			{ fieldname: "amount", fieldtype: "Currency", label: __("Amount"), reqd: 1, onchange: () => say() },
			{ fieldtype: "Column Break" },
			{ fieldname: "posting_date", fieldtype: "Date", label: __("Posting Date"), default: frappe.datetime.get_today(), reqd: 1 },
			{ fieldtype: "Section Break" },
			{ fieldname: "result", fieldtype: "HTML" },
			{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1, max_height: "90px" },
		],
		primary_action_label: __("Adjust"),
		primary_action: async ({ direction, amount, posting_date, reason }) => {
			dialog.disable_primary_action();
			try {
				const journal = await frappe.xcall("imogi_finance.accrual.adjust", { register: frm.doc.name, direction, amount, posting_date, reason });
				dialog.hide();
				frappe.show_alert({ message: __("Adjusted: {0}", [journal]), indicator: "green" });
				frm.reload_doc();
			} finally {
				dialog.enable_primary_action();
			}
		},
	});
	dialog.show();
	say();
}

// what settled it, or is reserved to: each document, its journal and how much of the accrual
function imf_accrual_history(frm) {
	const $area = frm.fields_dict.history_html.$wrapper.empty();
	if (!frm.doc.docstatus) return;
	const esc = frappe.utils.escape_html;
	const link = (doctype, name) => (name ? `<a href="/desk/${frappe.router.slug(doctype)}/${encodeURIComponent(name)}">${esc(name)}</a>` : "");
	const colour = { Reserved: "orange", Used: "gray", Active: "green", Cancelled: "red" };
	const money = (value) => format_number(value || 0, null, 0);
	// (a release or an adjustment has no bill)
	const bill = (row, value) => (["Release", "Adjustment"].includes(row.allocation_type) ? "" : money(value));
	frappe.xcall("imogi_finance.accrual.history", { register: frm.doc.name }).then((rows) => {
		// (a reservation used is the invoice's own line below it)
		rows = rows.filter((row) => row.status !== "Used");
		$area.html(
			rows.length
				? `<div style="overflow-x: auto"><table class="table" style="margin: 0; white-space: nowrap"><thead><tr><th>${__("Type")}</th><th>${__("Document")}</th><th>${__("Journal")}</th>
					<th class="text-right">${__("Accrual")}</th><th class="text-right">${__("Actual")}</th><th class="text-right">${__("Variance")}</th><th>${__("Status")}</th></tr></thead><tbody>${rows
						.map(
							(r) => `<tr><td>${__(r.allocation_type)}${r.realization ? `, ${__(r.realization)}` : ""}</td><td>${r.reason ? `<span title="${esc(r.reason)}">${esc(frappe.ellipsis(r.reason, 45))}</span>` : link(r.reference_doctype, r.reference_name)}</td><td>${link("Journal Entry", r.journal_entry)}</td>
							<td class="text-right">${money(r.allocated_amount)}</td><td class="text-right">${bill(r, r.actual_amount)}</td><td class="text-right">${bill(r, r.variance)}</td>
							<td><span class="indicator-pill ${colour[r.status] || "gray"}">${__(r.status)}</span></td></tr>`
						)
						.join("")}</tbody></table></div>`
				: `<p class="text-muted">${__("Nothing settles it yet.")}</p>`
		);
	});
}
