// Copyright (c) 2026, Imogi Indonesia and contributors
// The depreciation schedule's table, measured again once it is really on screen.
//
// ERPNext builds it during refresh(), and frappe-datatable takes its viewport from
// getComputedStyle() at that moment (renderRows: `height: computedStyle.height`). Built inside a
// tab that is still display:none -- or before the form has finished laying itself out -- it
// measures nothing, and ends up with no inner scroll: the whole table grows down the page and the
// months run past the bottom. Nothing measures it again afterwards either, because the datatable's
// own resize handler only touches column widths:
//
//     onWindowResize() { this.distributeRemainingWidth(); this.refreshColumnWidth(); this.setBodyStyle(); }
//
// which is why a reload taken while already on the tab was the only thing that looked right.
//
// The redraw is ERPNext's own trigger -- same fetch, same renderer -- and runs at most once per
// refresh. Two ways in, because there are two ways the tab gets on screen:
//
//   - opened later: the wrapper goes from no height to some, and the observer catches that
//   - already open (a link ending #depreciation_tab): nothing ever changes size, so the frame
//     wait catches it instead, as soon as the table exists and the wrapper has a height

frappe.ui.form.on("Asset", {
	refresh(frm) {
		imf_asset_fit_schedule(frm);
	},
});

function imf_asset_fit_schedule(frm) {
	const wrapper = frm.fields_dict?.depreciation_schedule_view?.wrapper;
	if (!wrapper) return;

	// a refresh rebuilds the table, so anything watching the last one is spent
	frm.__imf_schedule_watch?.disconnect();
	frm.__imf_schedule_watch = null;
	frm.__imf_schedule_fitted = false;

	const redraw = () => {
		if (frm.__imf_schedule_fitted) return true;
		// ERPNext's fetch is async: there may be no table yet, and a hidden ancestor leaves the
		// wrapper at no height, which is the whole problem
		if (!wrapper.querySelector(".datatable") || !wrapper.offsetHeight) return false;

		frm.__imf_schedule_fitted = true;
		frm.__imf_schedule_watch?.disconnect();
		frm.__imf_schedule_watch = null;
		frm.trigger("setup_chart_and_depr_schedule_view");
		return true;
	};

	if (window.ResizeObserver) {
		const watch = new ResizeObserver(() => redraw());
		watch.observe(wrapper);
		frm.__imf_schedule_watch = watch;
	}

	// (bounded: about three seconds of frames, and it stops the moment it has done its work or the
	// observer has. A form whose Depreciation tab is never opened simply runs out and leaves it.)
	let frames = 0;
	const wait = () => {
		if (frm.__imf_schedule_fitted || frames++ > 180) return;
		if (!redraw()) requestAnimationFrame(wait);
	};
	requestAnimationFrame(wait);
}
