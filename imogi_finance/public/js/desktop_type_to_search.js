// Desktop (app grid) page: start typing anywhere to search, no need to click the search bar first.
// The first key opens the Awesomebar and every key typed before its input has focus is carried
// over into it, so fast typing loses nothing.
(() => {
	if (frappe._imf_desktop_type_to_search) return;
	frappe._imf_desktop_type_to_search = true;

	let pending = null;

	$(document).on("keydown", (e) => {
		if (e.ctrlKey || e.metaKey || e.altKey || e.key.length !== 1) return;

		if (pending !== null) {
			pending += e.key;
			e.preventDefault();
			return;
		}

		if (!["desktop", ""].includes(frappe.get_route()?.[0] || "")) return;
		if (frappe.pages["desktop"]?.desktop_page?.edit_mode) return;
		// space scrolls the page, "?" opens the keyboard shortcuts dialog
		if (e.key === " " || e.key === "?" || $(".modal.show").length) return;
		const target = e.target;
		if ($(target).is("input, textarea, select, [contenteditable], [contenteditable] *")) return;

		const $button = $(".desktop-search-wrapper #desktop-navbar-modal-search:visible");
		if (!$button.length) return;

		e.preventDefault();
		pending = e.key;
		$button.trigger("click");

		setTimeout(() => {
			const input = $(".modal.show #navbar-search").get(0);
			const text = pending;
			pending = null;
			if (!input) return;
			input.focus();
			input.value = text;
			// Awesomplete searches on "input"
			input.dispatchEvent(new Event("input", { bubbles: true }));
		}, 50);
	});
})();
