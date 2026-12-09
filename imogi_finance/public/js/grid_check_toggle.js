// A grid's Check-type column shows a static preview (a plain, clearly-ticked checkmark) until its
// own row becomes the "open" one - Frappe's own click handler (grid_row.js toggle_editable_row)
// only reveals the real checkbox input then, skinned as a sliding switch (otobitz_switch_check.js).
//
// Two things reported live, both confirmed by reading the real value afterward (cur_frm.doc...,
// correct every time) - this was never a data bug, purely what the row shows:
//
// 1. A first click on a not-yet-open row's Check column lands on that static preview, never the
//    real input, so nothing actually toggles - only the row opens. Invisible for every other
//    field type (that same click goes on to focus the newly-revealed real input), but a checkbox
//    has nothing to focus into, so it took a second click once the row was already open to
//    register at all.
// 2. Even once it does register, the row stays open afterward showing the switch - which reads,
//    at a glance, as "still off" (confirmed correct underneath, just a far less obvious visual
//    than the plain checkmark the row's own Edit Row dialog leaves behind once closed).
//
// One click now does what toggling it from the Edit Row dialog already did: registers immediately
// (first fix below) and closes straight back to the clearly-ticked static view (second fix).
(() => {
	$(document).on("click", ".grid-row .grid-static-col[data-fieldtype='Check']", function (e) {
		const $col = $(this);
		// field-area is display:none until the row opens, so a click can only ever land inside it
		// once it's already visible - meaning this row was already open and the click landed on
		// the real checkbox directly, which already toggled on its own; firing it again here
		// would flip it straight back. Anything else in the column (the static preview, its own
		// padding, ...) is the "row wasn't open yet" case the trigger below exists for.
		if (!$(e.target).closest(".field-area").length) {
			const checkbox = $col.find(".field-area input[type='checkbox']");
			if (checkbox.length) checkbox.trigger("click");
		}
		// Either way the value is set now - close the row back to its static view (the same
		// plain checkmark the Edit Row dialog leaves behind) instead of leaving it open on the
		// switch. Deferred a tick so the click's own change handling (incl. whatever a doctype's
		// own scripts do on this field's change event) runs first.
		setTimeout(() => {
			const row = $col.closest(".grid-row").data("grid_row");
			if (row && frappe.ui.form.editable_row === row) row.toggle_editable_row(false);
		}, 0);
	});
})();
