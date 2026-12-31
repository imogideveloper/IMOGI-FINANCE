// Every page's breadcrumb whole (its last crumb the document's, the list's or the report's name): when it does not fit beside the
// toolbar, room made in turn, only as much as needed: the empty space between the two, then the word "Cabang:" of the branch switch
// (otobitz_branch_switcher.js), then the previous / next document arrows, then the print icon (both in the ... menu too), then what the
// page belongs to (a form's list, a list's or report's module) by an arrow back to it instead of its name (user 2026-12-31, "berlaku
// global"). Measured again on every refresh of a form and on a resize; nothing left out on a page with room (a wider screen).
(() => {
	if (window.imogi_finance?._title_room) return;
	frappe.provide("imogi_finance");
	imogi_finance._title_room = true;

	const STEPS = ["at-room-close", "at-room-branch", "at-room-arrows", "at-room-print", "at-room-parent"];
	// (each crumb's width against what it would take with all the room there is, to the fraction: half a pixel short already costs its
	// last three letters, "CG-2026-000...", and scrollWidth, in whole pixels, does not see it)
	const cut = (nav) => {
		const crumbs = [...nav.children].filter((li) => li.offsetParent);
		const widths = () => crumbs.map((li) => li.getBoundingClientRect().width);
		const now = widths();
		nav.classList.add("at-room-whole");
		const whole = widths();
		nav.classList.remove("at-room-whole");
		return whole.some((width, i) => width > now[i] + 0.05);
	};

	// (true: whole now)
	function fit() {
		const body = document.body;
		body.classList.remove(...STEPS);
		const nav = [...document.querySelectorAll(".navbar-breadcrumbs")].find((el) => el.offsetParent);
		if (!nav) return true;
		const before = nav.querySelector("a.imf-crumb-back");
		if (before) {
			before.classList.remove("imf-crumb-back");
			before.removeAttribute("title");
			before.removeAttribute("aria-label");
		}
		for (const step of STEPS) {
			if (!cut(nav)) return true;
			body.classList.add(step);
			if (step === "at-room-parent") arrow(nav);
		}
		return !cut(nav);
	}
	// what the page belongs to: the crumb before its own, the home icon aside
	function arrow(nav) {
		const crumbs = [...nav.children].filter((li) => li.offsetParent);
		const back = crumbs.length > 2 && crumbs.at(-2).querySelector("a[href]");
		if (!back) return;
		back.classList.add("imf-crumb-back");
		back.title = __("Kembali ke {0}", [back.textContent.trim()]);
		back.setAttribute("aria-label", back.title);
	}
	// (asked by what is put beside the title: otobitz_document_branch.js)
	imogi_finance.fit_title = fit;

	// (what stands beside the title is placed in the same go: otobitz_document_branch.js)
	const run = () => (imogi_finance.place_beside_title || fit)();

	// on a form's refresh, again as its title and its toolbar's buttons come (some form scripts add theirs later);
	// and whenever the breadcrumb or the toolbar change width
	let timers = [];
	const schedule = () => {
		timers.forEach(clearTimeout);
		timers = [0, 150, 600, 1500].map((delay) => setTimeout(run, delay));
	};
	$(document).on("form-refresh page-change", schedule);
	window.addEventListener("resize", schedule);
	// (from one report to the next the page stays the same)
	frappe.router?.on?.("change", schedule);
	const watched = new WeakSet();
	// (at once, before it is painted: a frame later the page is seen to jump)
	const observer = new ResizeObserver(() => run());
	$(document).on("form-refresh page-change", () => {
		for (const el of document.querySelectorAll(".navbar-breadcrumbs, .page-head .page-actions")) {
			if (watched.has(el)) continue;
			watched.add(el);
			observer.observe(el);
		}
	});
})();
