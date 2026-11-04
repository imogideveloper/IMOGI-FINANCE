// Forms (every doctype): the right sidebar (Assign, Attachments, Tags, Share, Followed by, created /
// modified, ...) moves into a panel opened from one button in the top bar, so the form gets the width.
// The image of doctypes with an image field (e.g. the Item photo) goes to the record header
// (form_header.js).
// Print, which Frappe puts inside the sidebar, gets its own top bar button.
(() => {
	const { Sidebar, Toolbar } = frappe.ui.form;
	if (!Sidebar || !Toolbar || Sidebar.prototype._imf_menu) return;
	Sidebar.prototype._imf_menu = true;

	const make = Sidebar.prototype.make;
	Sidebar.prototype.make = function () {
		make.call(this);

		// .overlay-sidebar slides the sidebar off screen below 992px (Frappe's mobile drawer)
		this.sidebar.removeClass("overlay-sidebar hidden-xs hidden-sm");
		this.sidebar.find(".form-print").remove();

		this.page.sidebar.addClass("hide-sidebar");

		this.page.wrapper.find(".at-form-info-panel").remove();
		this.at_panel = $('<div class="layout-side-section at-form-info-panel"></div>')
			.append(this.sidebar)
			.appendTo(this.page.wrapper);

		$(document).on("mousedown", (e) => {
			if (!this.at_panel.hasClass("at-open")) return;
			const $t = $(e.target);
			// dialogs, dropdowns and pickers opened from the panel live outside it
			if (
				$t.closest(
					".at-form-info-panel, .at-form-info-btn, .modal, .awesomplete, .dropdown-menu, .popover, .datepicker"
				).length
			)
				return;
			this.at_toggle(false);
		});
		$(window).on("resize", () => this.at_toggle(false));
		frappe.router.on("change", () => this.at_toggle(false));

		this.refresh();
	};

	Sidebar.prototype.at_toggle = function (open) {
		if (!this.at_panel) return;
		open = open ?? !this.at_panel.hasClass("at-open");
		const $button = this.page.icon_group.find(".at-form-info-btn");
		if (open) {
			const rect = $button.get(0)?.getBoundingClientRect();
			if (!rect) return;
			this.at_panel.css({
				top: rect.bottom + 6,
				right: Math.max(window.innerWidth - rect.right, 16),
				maxHeight: window.innerHeight - rect.bottom - 22,
			});
		}
		this.at_panel.toggleClass("at-open", open);
		$button.toggleClass("at-active", open);
	};

	// the count lives on the button, so it has to be rewritten whenever the sidebar is
	Sidebar.prototype.at_count = function () {
		const $badge = this.page?.icon_group?.find(".at-form-info-btn .at-form-info-count");
		if (!$badge?.length) return;
		const files = this.frm?.attachments?.get_attachments?.() || [];
		// empty string, not "0": the badge is hidden by :empty rather than by a class
		$badge.text(files.length || "");
	};

	const refresh = Sidebar.prototype.refresh;
	Sidebar.prototype.refresh = function () {
		refresh.call(this);
		if (!this.at_panel) return;
		this.page.sidebar.addClass("hide-sidebar");
		this.at_count();
		if (this.frm.doc.__islocal) this.at_toggle(false);
	};

	const make_menu = Toolbar.prototype.make_menu;
	Toolbar.prototype.make_menu = function () {
		// clears the top bar icons, so ours are added again on every call
		make_menu.call(this);
		if (!frappe.boot.desk_settings.form_sidebar || this.frm.is_new()) return;

		const $icons = this.page.icon_group;
		const added = [];
		if (frappe.model.can_print_doc(this.frm)) {
			added.push(
				this.page.add_action_icon("printer", () => this.frm.print_doc(), "", __("Print"))
			);
		}
		// A bare glyph did not read as "the attachments are in here" -- nobody guesses a panel's
		// contents from an icon. So the button carries a paperclip, a label, and the number of
		// files on the record, which also answers "is there anything in there" without opening it.
		added.push(
			this.page
				.add_action_icon(
					"es-line-attachment",
					() => this.frm.sidebar?.at_toggle(),
					"at-form-info-btn",
					__("Lampiran, Assign, Tags, Share & Info")
				)
				.append(
					`<span class="at-form-info-label">${__("Lampiran")}</span>` +
						`<span class="at-form-info-count"></span>`
				)
		);
		// in front of the previous / next record arrows
		$icons.prepend(added);
	};
})();
