// A form's / list's breadcrumb whole (its last crumb the document's / doctype's title): when it does not fit beside the toolbar, room
// made in turn, only as much as needed: the previous / next document arrows left out, then the print icon (both
// in the ... menu too), then the workspace crumb (the sidebar says where one is). Measured again on every refresh
// of a form and on a resize; nothing left out on a page with room (another form, a wider screen).
(() => {
	if (window.imogi_finance?._title_room) return;
	frappe.provide("imogi_finance");
	imogi_finance._title_room = true;

	const STEPS = ["at-room-arrows", "at-room-print", "at-room-workspace"];
	const cut = (nav) =>
		[...nav.querySelectorAll(".title-text, .title-text-form, .ellipsis, a")].some(
			(el) => el.offsetParent && el.scrollWidth > el.clientWidth + 1
		);

	function fit() {
		const body = document.body;
		body.classList.remove(...STEPS);
		if (!["Form", "List"].includes(frappe.get_route?.()?.[0])) return;
		const nav = document.querySelector(".navbar-breadcrumbs");
		if (!nav) return;
		for (const step of STEPS) {
			if (!cut(nav)) return;
			body.classList.add(step);
		}
	}

	// on a form's refresh, again as its title and its toolbar's buttons come (some form scripts add theirs later);
	// and whenever the breadcrumb or the toolbar change width
	let timers = [];
	const schedule = () => {
		timers.forEach(clearTimeout);
		timers = [150, 600, 1500].map((delay) => setTimeout(fit, delay));
	};
	$(document).on("form-refresh page-change", schedule);
	window.addEventListener("resize", schedule);
	const watched = new WeakSet();
	const observer = new ResizeObserver(() => schedule());
	$(document).on("form-refresh page-change", () => {
		for (const el of document.querySelectorAll(".navbar-breadcrumbs, .page-head .page-actions")) {
			if (watched.has(el)) continue;
			watched.add(el);
			observer.observe(el);
		}
	});
})();
