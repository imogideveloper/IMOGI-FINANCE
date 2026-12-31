// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

// A document's number at the top of its form, whole and one click to copy (user 2026-12-31: a Sales Invoice showed its customer's name
// there, its number nowhere). A transaction is told by its number, what stood there on hover; a master (Employee, Asset) keeps its name,
// and the button copies its ID. Room for both: form_title_room.js.
(() => {
	// (submitted like a transaction, spoken of by its name)
	const NAMED = ["Asset"];
	const crumb_now = () => [...document.querySelectorAll(".navbar-breadcrumbs")].find((el) => el.offsetParent)?.querySelector(".title-text-form");

	function put() {
		const frm = window.cur_frm;
		const crumb = crumb_now();
		const old = document.querySelector(".imf-copy-id");
		if (frappe.get_route?.()?.[0] !== "Form" || !frm || !crumb || frm.is_new() || frm.meta.issingle) return old?.remove();
		const name = String(frm.doc.name);
		const random = frm.meta.autoname === "hash" || frm.meta.naming_rule === "Random";
		// (its text alone: Frappe puts its edit icon in there too; a number shown shorter already stays)
		const text = [...crumb.childNodes].find((node) => node.nodeType === Node.TEXT_NODE);
		const shown = (text?.textContent || "").trim();
		if (text && frm.meta.is_submittable && !random && !NAMED.includes(frm.doctype) && shown && !name.endsWith(shown)) {
			crumb.title = `${name} · ${shown}`;
			text.textContent = name;
		}
		const nav = crumb.closest(".navbar-breadcrumbs");
		if (old?.dataset.name === name && old.previousElementSibling === nav) return;
		old?.remove();
		const button = document.createElement("button");
		button.type = "button";
		button.className = "btn-reset imf-copy-id";
		button.dataset.name = name;
		button.title = __("Salin {0}", [name]);
		button.setAttribute("aria-label", button.title);
		button.innerHTML = frappe.utils.icon("copy", "sm");
		button.addEventListener("click", (e) => {
			e.preventDefault();
			e.stopPropagation();
			frappe.utils.copy_to_clipboard(name, __("{0} disalin", [frappe.utils.escape_html(name)]));
		});
		nav.after(button);
	}

	// (after Frappe has drawn the breadcrumb, and again as a form script or a late refresh writes it anew)
	let timers = [];
	$(document).on("form-refresh page-change", () => {
		timers.forEach(clearTimeout);
		timers = [0, 120, 500].map((delay) => setTimeout(put, delay));
	});

	$("<style>")
		.text(
			`.imf-copy-id { flex: none; display: inline-flex; align-items: center; margin-left: 6px; padding: 4px; border-radius: 6px; color: var(--text-muted); }
			.imf-copy-id:hover, .imf-copy-id:focus-visible { background: var(--at-sidebar-active-bg, #e3eeff); color: #2563b8; }`
		)
		.appendTo(document.head);
})();
