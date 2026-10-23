// ERPNext's Budget shown as Account Budget (one account's budget, a Budget Plan's line) where it is named as a
// document: the breadcrumb (rebuilt on every route: watched). Its list's title and button: budget_list.js; its
// sidebar entries and link fields: their labels. Not a translation: "Budget" alone is also the module, the
// Expense Request's tab and many columns.
(() => {
	const LABEL = "Account Budget";

	function relabel() {
		document.querySelectorAll('.navbar-breadcrumbs a.title-text[href$="/budget"]').forEach((a) => {
			if (a.textContent.trim() === __("Budget")) a.textContent = __(LABEL);
		});
	}

	// (the breadcrumbs may be made anew: the page watched, once a frame)
	let queued = false;
	$(document).on("app_ready", () => {
		relabel();
		new MutationObserver(() => {
			if (queued) return;
			queued = true;
			requestAnimationFrame(() => {
				queued = false;
				relabel();
			});
		}).observe(document.body, { childList: true, subtree: true });
	});
})();
