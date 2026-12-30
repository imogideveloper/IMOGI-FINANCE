// Form helpers shared across doctypes.
frappe.provide("imogi_finance");

// Keep these fields visible when empty and read-only, where Frappe's "Hide Empty Read-only
// Fields" setting would otherwise drop them (submitted documents, system-filled status fields).
imogi_finance.show_when_empty = function (frm, fieldnames) {
	let patched = false;
	for (const fieldname of fieldnames) {
		const field = frm.fields_dict[fieldname];
		if (!field || field._imf_show_empty) continue;
		field._imf_show_empty = true;
		patched = true;

		const get_status = field.get_status;
		field.get_status = function (explain) {
			const status = get_status.call(this, explain);
			if (status !== "None" || cint(this.df.hidden) || cint(this.df.hidden_due_to_dependency)) {
				return status;
			}
			// only undo the empty-value hiding, never a permission-based "None"
			const perm_status = frappe.perm.get_field_display_status(this.df, this.frm.doc, this.frm.perm);
			return perm_status === "Read" ? "Read" : status;
		};
		field.refresh();
	}
	// the form's sections were already sized up (layout.refresh runs before the refresh event): one
	// holding only these fields, e.g. Taxes and Charges (Tax Category, Tax Template, Shipping Rule) on
	// a submitted order, stayed hidden as empty until the next refresh
	if (patched) frm.layout?.refresh_sections();
};

// Odoo-style smart buttons: small buttons with a count at the right end of the form's tab bar, each
// opening the related documents. Call on every refresh with the form's current set (replaces the old).
//   buttons: [{ label, count, icon, click }]
const SMART_BUTTONS_SHOWN = 4; // the rest go into a "+N" menu
imogi_finance.set_smart_buttons = function (frm, buttons) {
	const $bar = frm.layout?.wrapper?.find(".form-tabs-list").first();
	if (!$bar?.length) return;
	$bar.find(".at-smart-buttons").remove();
	if (!buttons.length) return;

	// as the Connections tab shows them: "?" when too slow to count, at most 99+
	const format_count = (count) => (count === "?" ? "?" : cint(count) > 99 ? "99+" : cint(count));
	const $group = $(`<div class="at-smart-buttons"></div>`).appendTo($bar);
	for (const button of buttons.slice(0, SMART_BUTTONS_SHOWN)) {
		$(`<button type="button" class="btn btn-default btn-sm at-smart-button">
			${button.icon ? frappe.utils.icon(button.icon, "sm") : ""}
			<span class="at-smart-button-label">${frappe.utils.escape_html(__(button.label))}</span>
			<span class="at-smart-button-count">${format_count(button.count)}</span>
		</button>`)
			.on("click", button.click)
			.appendTo($group);
	}

	// the rest in a "+N" menu, so they never crowd out the tabs
	const rest = buttons.slice(SMART_BUTTONS_SHOWN);
	if (!rest.length) return;
	const $more = $(`<div class="dropdown">
		<button type="button" class="btn btn-default btn-sm at-smart-button" data-toggle="dropdown"
			aria-haspopup="true" aria-expanded="false" title="${__("More")}">+${rest.length}</button>
		<div class="dropdown-menu dropdown-menu-right"></div>
	</div>`).appendTo($group);
	for (const button of rest) {
		$(`<a class="dropdown-item at-smart-button" href="#">
			<span class="at-smart-button-label">${frappe.utils.escape_html(__(button.label))}</span>
			<span class="at-smart-button-count">${format_count(button.count)}</span>
		</a>`)
			.on("click", (e) => {
				e.preventDefault();
				button.click();
			})
			.appendTo($more.find(".dropdown-menu"));
	}
};

// One label column for the whole form: label | input layouts size the label column per form column (the
// longest label in it), so each section's inputs start at a different x. Measure the longest label text
// across the form (also on a tab not shown) and share it (--at-label-width, used by the form's CSS) so every
// section, left and right column alike, lines up. per_tab: one column per tab instead (a long label on one tab,
// e.g. the Purchase Invoice's Payment Terms Template, does not narrow the inputs of another). Re-measured on refresh and on edits (fields shown / hidden by depends_on).
imogi_finance.align_label_column = function (frm, { per_tab = false } = {}) {
	const measure = () => {
		const wrapper = frm.layout?.wrapper?.get(0);
		if (!wrapper) return;
		const range = document.createRange();
		const context = (imogi_finance._label_canvas ||= document.createElement("canvas")).getContext("2d");
		let widest = 0;
		// per_tab: the widest label of each tab (its own label column; the form's for what is on no tab)
		const per_tab_widths = per_tab ? new Map() : null;
		wrapper
			.querySelectorAll(
				".form-column > form > .frappe-control:not(.hide-control) :is(.control-label, .label-area)"
			)
			.forEach((label) => {
				if (!label.textContent.trim()) return;
				// totals in line with a table column (align_totals_under_column) have their own labels, on the right;
				// a table's label is above it, not in the label column
				if (label.closest(".form-section.at-totals-under")) return;
				if (label.closest(".frappe-control")?.dataset.fieldtype === "Table") return;
				// an expanded child-table row carries a form layout of its own; its labels belong to
				// that row, not to this form's label column, and would widen it for every section
				if (label.closest(".form-in-grid")) return;
				let width;
				if (label.offsetParent) {
					// the text's own width: the label box itself is stretched to the current column width
					range.selectNodeContents(label);
					width = range.getBoundingClientRect().width;
				}
				// a label already wrapped over two lines (a site's CSS letting long labels wrap) measures only its
				// longest line: measured as one line below, as on a tab not shown, so the column does not stay narrow
				const wrapped =
					label.offsetParent &&
					new Set([...range.getClientRects()].map((rect) => Math.round(rect.top))).size > 1;
				if (label.offsetParent && !wrapped) {
					// measured above
				} else {
					// on a tab not shown or in a collapsed section (nothing to measure in the page): the text in the
					// label's font, so those share the column too. Not what is hidden otherwise (by CSS), nor
					// checkboxes (settings worded as sentences, e.g. Supplier's "Allow purchase invoice creation
					// without ...", which would stretch the column for every field).
					if (label.closest(".frappe-control")?.dataset.fieldtype === "Check") return;
					for (let el = label.parentElement; el && el !== wrapper; el = el.parentElement) {
						if (el.matches(".tab-pane, .section-body")) continue;
						if (getComputedStyle(el).display === "none") return;
					}
					// the label's own text (a checkbox's label also holds its description, in an info card)
					const text = [...label.childNodes]
						.filter((node) => node.nodeType === Node.TEXT_NODE)
						.map((node) => node.textContent)
						.join("")
						.trim();
					if (!text) return;
					const style = getComputedStyle(label);
					context.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
					width = context.measureText(text).width + (parseFloat(style.letterSpacing) || 0) * text.length;
					// the description's info icon next to it
					if (label.querySelector(":scope > .info-trigger")) width += 18;
				}
				// a label allowed to wrap needs its padding in the column too, or it wraps again (also once measured
				// on one line, so the column stays the same at every re-measure)
				const label_style = getComputedStyle(label);
				if (label_style.whiteSpace !== "nowrap") {
					width += (parseFloat(label_style.paddingLeft) || 0) + (parseFloat(label_style.paddingRight) || 0) + 1;
				}
				// + the " *" a mandatory field's label gets from ::after, which the range leaves out. Room for it on every
				// label: one that becomes mandatory later (a Payment Entry's Cheque/Reference Date, once the party is
				// chosen) moved every input of the tab
				const asterisk = 12;
				widest = Math.max(widest, width + asterisk);
				const tab = per_tab_widths && label.closest(".tab-pane");
				if (tab) per_tab_widths.set(tab, Math.max(per_tab_widths.get(tab) || 0, width + asterisk));
			});
		if (widest) wrapper.style.setProperty("--at-label-width", `${Math.ceil(widest) + 2}px`);
		if (per_tab_widths) {
			for (const [tab, width] of per_tab_widths) tab.style.setProperty("--at-label-width", `${Math.ceil(width) + 2}px`);
		}
	};
	const schedule = () => {
		cancelAnimationFrame(frm._at_label_frame);
		frm._at_label_frame = requestAnimationFrame(measure);
	};

	schedule();
	// again once the totals sections are known (align_totals_under_column marks them after this measures)
	frm._at_label_schedule = schedule;
	if (!frm._at_label_column) {
		frm._at_label_column = true;
		$(frm.wrapper).on("dirty", schedule);
		// a tab shown for the first time (hidden labels measure 0). "click" fires before Bootstrap's tab-pane
		// fade transition finishes, so the incoming tab can still be mid-transition (and the outgoing one not
		// yet hidden) when schedule()'s single rAF measures - under-measuring the incoming tab's real label
		// width (same race tax_invoice_tab.js's own tab listener already works around, with the same delay).
		// Giving the transition time to settle first keeps every re-measure past it accurate too.
		frm.layout?.wrapper?.on("shown.bs.tab click", ".form-tabs .nav-link", () => setTimeout(schedule, 50));
	}
};

// Currency inputs formatted while typing (Rp 319.125.000 instead of 319125000 until the field is left), with
// the currency symbol shown in front. Frappe only formats on change (blur / Enter) and reads the grouped
// text back fine (its number parsing drops the group separators), so this is display only. Every Currency
// control gets it (see the ControlCurrency patch below); grid cells and other input-only controls get the
// formatting without the symbol, which would crowd them.
imogi_finance.attach_live_currency = function (control) {
	if (!control?.$input || control.$input.data("at-live-currency")) return;
	control.$input.data("at-live-currency", true);

	if (!control.only_input && control.$wrapper) {
		const $box = control.$wrapper.addClass("at-live-currency").find(".control-input");
		// the symbol of the document's currency at the time (it can change, e.g. with the price list)
		const set_symbol = () => {
			const doc = control.doc || control.frm?.doc;
			const currency = frappe.meta.get_field_currency(control.df, doc);
			$box.attr("data-currency-symbol", get_currency_symbol(currency) || "");
		};
		set_symbol();
		control.$input.on("focus", set_symbol);
	}

	control.$input.on("input", (e) => {
		const input = e.target;
		const { group_sep, decimal_str, precision } = get_number_format_info(control.get_number_format());
		const text = input.value;
		const caret = input.selectionStart ?? text.length;
		const is_kept = (ch) => /\d/.test(ch) || (decimal_str && ch === decimal_str);
		// digits (and the decimal mark) before the caret: the caret goes back after as many
		const kept_before = [...text.slice(0, caret)].filter(is_kept).length;

		const negative = text.trim().startsWith("-");
		const at = decimal_str ? text.indexOf(decimal_str) : -1;
		let int_part = (at === -1 ? text : text.slice(0, at)).replace(/\D/g, "").replace(/^0+(?=\d)/, "");
		const dec_part = at === -1 ? null : text.slice(at + 1).replace(/\D/g, "").slice(0, precision);
		int_part = int_part.replace(/\B(?=(\d{3})+(?!\d))/g, group_sep);
		const formatted =
			(negative ? "-" : "") + int_part + (dec_part === null || !precision ? "" : decimal_str + dec_part);
		if (formatted === text) return;

		input.value = formatted;
		let pos = 0;
		for (let seen = 0; pos < formatted.length && seen < kept_before; pos++) {
			if (is_kept(formatted[pos])) seen++;
		}
		input.setSelectionRange(pos, pos);
	});
};

// kept for callers naming fields of a form (or of a dialog's { fields_dict })
imogi_finance.live_currency_input = function (frm, fieldnames) {
	for (const fieldname of fieldnames) imogi_finance.attach_live_currency(frm.fields_dict[fieldname]);
};

(() => {
	const ControlCurrency = frappe.ui.form.ControlCurrency;
	if (!ControlCurrency || ControlCurrency.prototype._at_live_currency) return;
	ControlCurrency.prototype._at_live_currency = true;
	const make_input = ControlCurrency.prototype.make_input;
	ControlCurrency.prototype.make_input = function (...args) {
		const result = make_input.apply(this, args);
		imogi_finance.attach_live_currency(this);
		return result;
	};
})();

// Checkboxes laid out side by side (each lays out its own label | box, see the CSS): the box sits right
// after its label, so a column of them with labels of different lengths doesn't line up. Measure the
// longest label text and share it (--at-check-pair-label, used by the form's CSS) so the boxes do.
imogi_finance.align_checkbox_labels = function (frm, fieldnames) {
	requestAnimationFrame(() => {
		const wrapper = frm.layout?.wrapper?.get(0);
		if (!wrapper) return;
		const range = document.createRange();
		let widest = 0;
		for (const fieldname of fieldnames) {
			const label = frm.fields_dict[fieldname]?.$wrapper.get(0)?.querySelector(".label-area");
			if (!label?.offsetParent) continue;
			// the text's own width: the label box itself is stretched to the shared width
			range.selectNodeContents(label);
			widest = Math.max(widest, range.getBoundingClientRect().width);
		}
		if (widest) wrapper.style.setProperty("--at-check-pair-label", `${Math.ceil(widest) + 2}px`);
	});
};

// Text / Long Text inputs (e.g. Item Price > Note) half of Frappe's 300px, so a mostly empty note doesn't
// take half the screen; still resizable by hand. Small Text keeps its 150px (it sets its own height after).
(() => {
	const ControlText = frappe.ui.form.ControlText;
	if (!ControlText || ControlText.prototype._at_half_height) return;
	ControlText.prototype._at_half_height = true;
	const make_input = ControlText.prototype.make_input;
	ControlText.prototype.make_input = function (...args) {
		const result = make_input.apply(this, args);
		this.$input?.css({ height: "150px" });
		return result;
	};
})();

// Link fetches (fetch_from, e.g. Item Price > UOM from Item Code) in dialogs / quick entries: Frappe's Link
// control calls the dialog's set_value detached (`const layout_set_value = this.layout?.set_value`), so it
// runs without `this` and throws ("reading 'fields_dict'"); the fetched fields stayed empty. Bind it to its
// dialog. after_set_value then refreshes the form's fields, but a dialog has no form.
(() => {
	const FieldGroup = frappe.ui.FieldGroup;
	if (FieldGroup && !FieldGroup.prototype._at_bound_set_value) {
		FieldGroup.prototype._at_bound_set_value = true;
		const make = FieldGroup.prototype.make;
		FieldGroup.prototype.make = function (...args) {
			this.set_value = this.set_value.bind(this);
			return make.apply(this, args);
		};
	}
	const ControlLink = frappe.ui.form.ControlLink;
	if (ControlLink && !ControlLink.prototype._at_dialog_safe) {
		ControlLink.prototype._at_dialog_safe = true;
		const after_set_value = ControlLink.prototype.after_set_value;
		ControlLink.prototype.after_set_value = function (...args) {
			if (!this.frm) return;
			return after_set_value.apply(this, args);
		};
	}
})();

// Totals under a table, in line with one of its columns (e.g. Total / Grand Total under the Rate column):
// every field of the given sections stacked on the right, each value box as wide as that column and ending
// where it ends, its label on the left. The column is measured (its width follows the table and the screen),
// again when the table is resized. layout: [{ grid: "items", column: "rate", sections: ["sb_last_purchase"] }];
// raise_beside_footer: the first section's first total on the row of the table's Add row buttons;
// block: the totals (labels and values) on a tinted block, as wide as the widest label (--at-total-label)
imogi_finance.align_totals_under_column = function (frm, layout) {
	const wrapper = frm.layout?.wrapper?.get(0);
	if (!wrapper) return;
	const measure = () => {
		for (const { grid, column, sections, raise_beside_footer, block } of layout) {
			// a block over several sections: one block, as wide as the widest label of them all; the sections
			// shown marked first / last (the block's rounded ends, see the CSS)
			if (block) {
				const shown = sections
					.map((fieldname) => wrapper.querySelector(`.form-section[data-fieldname="${fieldname}"]`))
					.filter((section) => section?.offsetParent);
				const labels = shown.flatMap((section) => [...section.querySelectorAll(".frappe-control .control-label")].filter((l) => l.offsetParent));
				const widest = Math.ceil(Math.max(0, ...labels.map((l) => l.getBoundingClientRect().width)));
				shown.forEach((section, i) => {
					section.style.setProperty("--at-total-label", `${widest}px`);
					section.classList.toggle("at-totals-block-first", i === 0);
					section.classList.toggle("at-totals-block-last", i === shown.length - 1);
				});
			}
			const cell = wrapper.querySelector(
				`.frappe-control[data-fieldname="${grid}"] .grid-heading-row [data-fieldname="${column}"]`
			);
			if (!cell?.offsetParent) continue;
			const col = cell.getBoundingClientRect();
			for (const fieldname of sections) {
				const section = wrapper.querySelector(`.form-section[data-fieldname="${fieldname}"]`);
				if (!section) continue;
				section.classList.add("at-totals-under");
				section.classList.toggle("at-totals-block", !!block);
				const form = [...section.querySelectorAll(".form-column > form")].find((f) => f.offsetParent);
				if (!form) continue;

				section.style.setProperty("--at-total-width", `${Math.round(col.width)}px`);
				section.style.setProperty(
					"--at-total-right",
					`${Math.max(0, Math.round(form.getBoundingClientRect().right - col.right))}px`
				);
				// the section right under the table: its first total up on the row of the table's Add row
				// buttons (left), instead of below them; none while those are hidden (submitted document)
				if (fieldname === sections[0] && raise_beside_footer) {
					const footer = cell.closest(".frappe-control")?.querySelector(".grid-footer");
					const box = [...section.querySelectorAll(".frappe-control .control-input-wrapper")].find(
						(el) => el.offsetParent
					);
					const shift = parseFloat(section.style.getPropertyValue("--at-total-shift")) || 0;
					const raise = footer?.offsetParent && box ? box.getBoundingClientRect().top + shift - footer.getBoundingClientRect().top : 0;
					section.style.setProperty("--at-total-shift", `${Math.max(0, Math.round(raise))}px`);
					// one divider under the table and its total, not one each
					section.previousElementSibling?.classList.toggle("at-totals-raised-over", raise > 0);
				}
				// a checkbox goes on the first row, at the start of the first column (see the CSS)
				const body = section.querySelector(".section-body").getBoundingClientRect();
				const first = form.getBoundingClientRect();
				section.style.setProperty("--at-check-top", `${Math.round(first.top - body.top)}px`);
				section.style.setProperty("--at-check-left", `${Math.round(first.left - body.left)}px`);
			}
		}
		// the shared label column without these sections' labels (see align_label_column)
		frm._at_label_schedule?.();
	};
	const schedule = () => {
		cancelAnimationFrame(frm._at_totals_frame);
		frm._at_totals_frame = requestAnimationFrame(measure);
	};
	schedule();
	frm._at_totals_observed ||= new Set();
	// the table, and the sections themselves: one shown only later (e.g. once the order has a total) is
	// measured when it appears
	const nodes = layout.flatMap(({ grid, sections }) => [
		frm.fields_dict[grid]?.wrapper,
		...sections.map((fieldname) => wrapper.querySelector(`.form-section[data-fieldname="${fieldname}"]`)),
	]);
	for (const el of nodes) {
		const node = el?.get ? el.get(0) : el;
		if (!node || frm._at_totals_observed.has(node)) continue;
		frm._at_totals_observed.add(node);
		new ResizeObserver(schedule).observe(node);
		// a label renamed (PPN 11%, PPh 23 2%): the block as wide as the widest again
		if (node.classList?.contains("form-section") && layout.some((entry) => entry.block)) {
			new MutationObserver(schedule).observe(node, { subtree: true, childList: true, characterData: true });
		}
	}
};

// Fields shown also when empty and read-only (Frappe hides those, e.g. a fetched Supplier NPWP not set, or every
// empty field of a submitted document): a header keeps its rows. Hidden ones and those whose depends_on is false
// stay hidden.
imogi_finance.keep_empty_fields = function (frm, fieldnames) {
	for (const fieldname of fieldnames) {
		const control = frm.fields_dict[fieldname];
		if (!control?.get_status || control._at_keep_empty) continue;
		control._at_keep_empty = true;
		const get_status = control.get_status.bind(control);
		control.get_status = (explain) => {
			const status = get_status(explain);
			const hidden = control.df.hidden || control.df.hidden_due_to_dependency;
			return status === "None" && !hidden ? "Read" : status;
		};
	}
};

// Fields always shown / always hidden whatever the doctype's own script toggles (e.g. ERPNext hides Company on a
// one-company site and shows Supplier Name when it differs from the supplier's ID): { fieldname: true | false }.
// Shown: editable on a draft (unless read-only), read-only once submitted.
imogi_finance.force_display = function (frm, fields) {
	for (const [fieldname, shown] of Object.entries(fields)) {
		const control = frm.fields_dict[fieldname];
		if (!control?.get_status || control._at_forced) continue;
		control._at_forced = true;
		const get_status = control.get_status.bind(control);
		control.get_status = (explain) => {
			if (!shown) return "None";
			const status = get_status(explain);
			if (status !== "None") return status;
			return frm.doc.docstatus === 0 && !control.df.read_only ? "Write" : "Read";
		};
	}
};
