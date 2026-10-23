// Form tabs (every doctype): instead of scrolling sideways, the tabs that don't fit go into a "»"
// menu at the end of the tab bar (like Fluent UI / Odoo). The active tab always stays visible: if it
// would overflow it takes the place of the last tab that fits. Refitted when the bar is resized and
// when Frappe shows / hides a tab or changes the active one.
(() => {
	const Layout = frappe.ui.form.Layout;
	if (!Layout || Layout.prototype._imf_tabs_overflow) return;
	Layout.prototype._imf_tabs_overflow = true;

	const OVERFLOW = "at-overflow";

	const setup_tabbed_layout = Layout.prototype.setup_tabbed_layout;
	Layout.prototype.setup_tabbed_layout = function () {
		setup_tabbed_layout.call(this);
		setup_overflow(this.tab_link_container);
	};

	function setup_overflow($tabs) {
		const $bar = $tabs.closest(".form-tabs-list").addClass("at-tabs-fit");
		const $more = $(`<div class="at-tabs-more dropdown hide">
			<button type="button" class="btn btn-default btn-xs at-tabs-more-btn" data-toggle="dropdown"
				aria-haspopup="true" aria-expanded="false" title="${__("More tabs")}">
				${frappe.utils.icon("chevrons-right", "sm")}<span class="at-tabs-more-count"></span>
			</button>
			<div class="dropdown-menu dropdown-menu-right"></div>
		</div>`).appendTo($bar);

		$more.find(".dropdown-menu").on("click", ".dropdown-item", (e) => {
			e.preventDefault();
			const index = $(e.currentTarget).data("index");
			$tabs.children("li.nav-item").eq(index).find(".nav-link").trigger("click");
		});

		let frame;
		const schedule = () => {
			cancelAnimationFrame(frame);
			frame = requestAnimationFrame(() => fit($tabs, $more));
		};

		// the tab list, not the bar: smart buttons next to it narrow it without resizing the bar
		new ResizeObserver(schedule).observe($tabs.get(0));
		new MutationObserver((records) => {
			// ignore our own at-overflow toggling, which would loop
			const changed = records.some(
				(r) =>
					r.type !== "attributes" ||
					strip(r.oldValue) !== strip(r.target.getAttribute("class"))
			);
			if (changed) schedule();
		}).observe($tabs.get(0), {
			childList: true,
			subtree: true,
			attributes: true,
			attributeFilter: ["class"],
			attributeOldValue: true,
		});
	}

	function strip(classes) {
		return (classes || "").replace(OVERFLOW, "").replace(/\s+/g, " ").trim();
	}

	function fit($tabs, $more) {
		const $items = $tabs.children("li.nav-item");
		$items.removeClass(OVERFLOW);
		$more.addClass("hide");

		const tabs = $items
			.toArray()
			.filter((li) => !$(li).hasClass("hide") && li.offsetParent !== null)
			.map((li) => ({ li, width: $(li).outerWidth(true) }));
		const available = $tabs.get(0).clientWidth;
		const total = tabs.reduce((sum, tab) => sum + tab.width, 0);
		if (!available || total <= available) return;

		$more.removeClass("hide");
		const room = available - $more.outerWidth(true);
		const active = tabs.find((tab) => $(tab.li).find(".nav-link").hasClass("active"));

		// tabs in order while they fit, keeping room for the active one
		let used = active ? active.width : 0;
		const hidden = [];
		let full = false;
		tabs.forEach((tab) => {
			if (tab === active) return;
			if (!full && used + tab.width <= room) {
				used += tab.width;
			} else {
				full = true;
				hidden.push(tab);
			}
		});

		hidden.forEach((tab) => $(tab.li).addClass(OVERFLOW));
		$more.find(".at-tabs-more-count").text(hidden.length);
		$more.find(".dropdown-menu").html(
			hidden
				.map(
					(tab) =>
						`<a class="dropdown-item" href="#" data-index="${$items.index(tab.li)}">
							${frappe.utils.escape_html($(tab.li).text().trim())}
						</a>`
				)
				.join("")
		);
	}
})();
