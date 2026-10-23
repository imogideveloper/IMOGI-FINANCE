// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

{% include "imogi_finance/public/js/vat_register.js" %}

// Deferred Expense Tracker: as of today by default; the document (invoice or payment voucher) without its "ACC-"
// (its kind, party and request on hover), the expense by its name (its description and prepaid account on hover), the months expensed as a pill
// (green when done, blue while running, gray not started); amounts whole; the table as wide as its area. Per Month:
// each line's months, with their journal date, status and journal.
frappe.query_reports["Deferred Expense Tracker"] = {
	filters: [
		{
			fieldname: "company",
			label: __("Company"),
			fieldtype: "Link",
			options: "Company",
			default: frappe.defaults.get_user_default("Company"),
			reqd: 1,
		},
		{ fieldname: "as_of_date", label: __("As Of"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1 },
		{
			fieldname: "prepaid_account",
			label: __("Prepaid Account"),
			fieldtype: "Link",
			options: "Account",
			get_query: () => ({
				query: "imogi_finance.imogi_finance.report.deferred_expense_tracker.deferred_expense_tracker.prepaid_accounts",
			}),
		},
		{
			fieldname: "status",
			label: __("Status"),
			fieldtype: "Select",
			depends_on: "eval:!doc.per_month",
			options: [
				{ value: "", label: __("Status") },
				{ value: "Running", label: __("Running") },
				{ value: "Not Started", label: __("Not Started") },
				{ value: "Completed", label: __("Completed") },
			],
		},
		// month by month: each line's months, one month (a closing's) or all, of one status or all
		{ fieldname: "per_month", label: __("Per Month"), fieldtype: "Check" },
		{ fieldname: "month", label: __("Month"), fieldtype: "Date", depends_on: "eval:doc.per_month" },
		{
			fieldname: "month_status",
			label: __("Month Status"),
			fieldtype: "Select",
			depends_on: "eval:doc.per_month",
			options: [
				{ value: "", label: __("Month Status") },
				{ value: "Booked", label: __("Booked") },
				{ value: "Due", label: __("Due") },
				{ value: "Upcoming", label: __("Upcoming") },
			],
		},
	],
	formatter(value, row, column, data, default_formatter) {
		const field = column.fieldname;
		if (["total", "expensed", "remaining", "amount"].includes(field)) {
			const text = format_number(value || 0, null, 0);
			return `<div style="text-align: right">${data ? text : `<b>${text}</b>`}</div>`;
		}
		if (!data) return ["months_done", "journal_date", "month_status", "journal"].includes(field) ? "" : default_formatter(value, row, column, data);
		const esc = frappe.utils.escape_html;
		if (field === "invoice" && value) {
			const title = [__(data.voucher_type), value, data.supplier_name || data.supplier, data.expense_request].filter(Boolean).join(" · ");
			return `<a href="/desk/${frappe.router.slug(data.voucher_type)}/${encodeURIComponent(value)}" title="${esc(title)}">${esc(value.replace(/^ACC-/, ""))}</a>`;
		}
		if (field === "expense_account" && value) {
			const name = value.replace(/ - [^-]+$/, "").replace(/^[\d.]+ - /, "");
			const title = [data.description, `${__("Prepaid")}: ${data.prepaid_account || ""}`, data.cost_center].filter(Boolean).join(" · ");
			return `<span title="${esc(title)}">${esc(name)}</span>`;
		}
		// month by month: the journal date (its month and number of the line's on hover), its status, its journal(s)
		if (field === "journal_date" && value) {
			const title = `${moment(data.month + "-01").format("MMMM YYYY")} · ${__("month {0}", [data.month_no])}`;
			return `<span title="${esc(title)}">${frappe.datetime.str_to_user(value)}</span>`;
		}
		if (field === "month_status" && value) {
			const color = { Booked: "green", Due: "orange", Upcoming: "gray" }[value] || "gray";
			const hint = { Due: __("Ended: booked by the monthly run at the start of the next month"), Upcoming: __("Not ended yet") }[value] || "";
			return `<span class="indicator-pill ${color}" title="${esc(hint)}">${__(value)}</span>`;
		}
		if (field === "journal" && value) {
			return value
				.split(", ")
				.map((name) =>
					name.startsWith("ACC-") || name.startsWith("JV-")
						? `<a href="/desk/journal-entry/${encodeURIComponent(name)}" title="${esc(name)}">${esc(name.replace(/^ACC-/, ""))}</a>`
						: `<span class="text-muted" title="${esc(__("Booked on the invoice itself (General Ledger)"))}">${esc(name)}</span>`
				)
				.join(", ");
		}
		if (field === "months_done") {
			const color = { Completed: "green", Running: "blue" }[data.status] || "gray";
			return `<span class="indicator-pill ${color}" title="${esc(__(data.status))}">${value} / ${data.months}</span>`;
		}
		return default_formatter(value, row, column, data);
	},
	// the payment vouchers' months ended booked now, instead of waiting for the monthly run (Purchase Invoices':
	// ERPNext's Process Deferred Accounting)
	onload(report) {
		if (!frappe.user.has_role(["Accounts Manager", "System Manager"])) return;
		report.page.add_inner_button(__("Book Due Months"), async () => {
			const made = await frappe.xcall("imogi_finance.deferred_expense.book_due_months_now");
			frappe.show_alert({
				message: made.length ? __("{0} month(s) expensed (Journal Entry).", [made.length]) : __("Nothing due: every ended month is expensed."),
				indicator: made.length ? "green" : "blue",
			});
			report.refresh();
		});
	},
	get_datatable_options(options) {
		return Object.assign(options, { serialNoColumn: false, inlineFilters: false, layout: "fixed" });
	},
	after_datatable_render(datatable) {
		imf_vat_register_fit(datatable, true, "expense_account");
		setTimeout(() => imf_vat_register_fit(datatable, true, "expense_account"), 120);
		const area = datatable.wrapper;
		if (!area || area._imf_fit_observer) return;
		let timer;
		area._imf_fit_observer = new ResizeObserver(() => {
			clearTimeout(timer);
			timer = setTimeout(() => imf_vat_register_fit(frappe.query_report.datatable, false, "expense_account"), 80);
		});
		area._imf_fit_observer.observe(area);
	},
};
