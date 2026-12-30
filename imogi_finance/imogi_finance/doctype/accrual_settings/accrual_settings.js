// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

// Accrual Settings of a company (design of the user, 2026-12-30): its switches at the left, how far a bill may be from its
// accrual at the right.
frappe.ui.form.on("Accrual Settings", {
	onload(frm) {
		if (frm.is_new() && !frm.doc.company) frm.set_value("company", frappe.defaults.get_user_default("Company"));
	},
	refresh(frm) {
		imf_accrual_settings_styles();
		const heading = (column, icon) => {
			const $label = frm.layout.wrapper.find(`.form-column[data-fieldname="${column}"] > .column-label`);
			if (!$label.find(".icon").length) $label.prepend(frappe.utils.icon(icon, "md"));
		};
		heading("settings_column", "sliders-horizontal");
		heading("variance_column", "percent");
		for (const fieldname of ["enabled", "match_bills", "allow_release", "variance_percent", "variance_amount"]) {
			const { $wrapper, df } = frm.fields_dict[fieldname];
			$wrapper.find(".help-box, .help").addClass("hide");
			if (df.fieldtype === "Check" && !$wrapper.find(".imf-accrual-settings-state").length) $('<span class="imf-accrual-settings-state"></span>').appendTo($wrapper.find("label").first());
		}
		imf_accrual_switches(frm);
	},
	enabled: imf_accrual_switches,
	match_bills: imf_accrual_switches,
	allow_release: imf_accrual_switches,
});

// On / Off beside each; the two others do nothing while the first is off
function imf_accrual_switches(frm) {
	for (const fieldname of ["enabled", "match_bills", "allow_release"]) {
		const { $wrapper } = frm.fields_dict[fieldname];
		$wrapper.find(".imf-accrual-settings-state").text(cint(frm.doc[fieldname]) ? __("On") : __("Off"));
		$wrapper.toggleClass("imf-accrual-settings-idle", fieldname !== "enabled" && !cint(frm.doc.enabled));
	}
}

function imf_accrual_settings_styles() {
	if (document.getElementById("imf-accrual-settings-styles")) return;
	const page = '[data-page-route="Accrual Settings"]';
	$(`<style id="imf-accrual-settings-styles">
		${page} .form-column > .column-label { display: flex; align-items: center; gap: 10px; margin: 0 0 14px; font-size: 16px; font-weight: 600; color: var(--heading-color); }
		html:not([data-theme="dark"]) ${page} .form-column > .column-label { color: #12337a; }
		${page} .form-column > .column-label .icon { stroke: #2563b8; margin: 0; }
		${page} .form-column > .form-column-description { padding: 0; margin: -4px 0 12px; font-size: var(--text-base); color: var(--text-muted); }
		${page} .frappe-control:is([data-fieldtype="Check"], [data-fieldtype="Percent"], [data-fieldtype="Currency"]):not(#_) { margin-bottom: 16px; }
		/* (the site's switches: otobitz_switch_check.js) */
		${page} .frappe-control[data-fieldtype="Check"]:not(#_) label { display: flex !important; align-items: center; gap: 12px !important; width: 100%; margin: 0; }
		${page} .frappe-control[data-fieldtype="Check"]:not(#_) .label-area { flex: 0 0 236px; max-width: 65%; white-space: nowrap !important; }
		${page} .imf-accrual-settings-state { color: var(--text-muted); }
		${page} .control-label:not(#_) { white-space: nowrap !important; }
		${page} :is([data-fieldname="variance_percent"], [data-fieldname="variance_amount"]) input:not(#_) { text-align: right; }
		${page} [data-fieldname="variance_percent"] .control-input { position: relative; }
		${page} [data-fieldname="variance_percent"] .control-input::after { content: "%"; position: absolute; right: 12px; top: 50%; transform: translateY(-50%); color: var(--text-muted); pointer-events: none; }
		${page} [data-fieldname="variance_percent"] input:not(#_) { padding-right: 32px; }
		${page} .imf-accrual-settings-idle { opacity: 0.5; }
		@media (min-width: 768px) {
			${page} .form-column[data-fieldname="variance_column"] { border-left: 1px solid var(--border-color); padding-left: 34px; }
		}
	</style>`).appendTo(document.head);
}
