// Imogi Finance sidebar: its sections (Expense & Approval, Budget Control, Tax & Compliance) closed whenever the
// app is opened and whenever the module is entered from another one (their keep_closed), not as they were left
// last time: Frappe keeps each sidebar's open / closed sections in the browser (section-breaks-state), so that
// memory of this sidebar is cleared on load and while the user is in another module. Inside the module, what
// the user opens stays open. Its section names in the menu names' color (Frappe greys them). A budget request
// turned off in Budget Control Settings: its menu item hidden.
(() => {
	const KEY = "section-breaks-state";
	const TITLE = "imogi finance";

	function forget() {
		try {
			const state = JSON.parse(localStorage.getItem(KEY) || "{}");
			const keys = Object.keys(state).filter((key) => key.toLowerCase() === TITLE);
			if (!keys.length) return;
			keys.forEach((key) => delete state[key]);
			localStorage.setItem(KEY, JSON.stringify(state));
		} catch (e) {
			// no storage (private window): nothing kept, nothing to forget
		}
	}

	forget();
	// (follows the theme: the sidebar's own text color)
	$(`<style id="imf-sidebar-styles">
		.body-sidebar[data-title="Imogi Finance"] .section-item :is(.section-break, .sidebar-item-label) {
			color: var(--sidebar-text-color) !important;
		}
	</style>`).appendTo(document.head);
	// the budget requests turned off (Budget Control Settings): their menu items hidden, in every sidebar
	const off = frappe.boot.imf_budget_requests_off || [];
	if (off.length) {
		$(`<style id="imf-requests-off">${off
			.map((doctype) => `.body-sidebar .sidebar-item-container[item-name="${doctype}"] { display: none !important; }`)
			.join("\n")}</style>`).appendTo(document.head);
	}
	$(document).on("app_ready", () => {
		frappe.router?.on("change", () => {
			if ((frappe.app?.sidebar?.workspace_title || "").toLowerCase() !== TITLE) forget();
		});
	});
})();
