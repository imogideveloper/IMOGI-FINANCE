// The desk's left sidebar as a drawer up to 991px wide (Frappe's own phone behaviour, under 576px, carried to tablets
// and narrow windows; Frappe shows an icon rail there): closed when a page opens, opened by the hamburger over the page
// (imogi_finance CSS, at-mobile-sidebar), closed again once a page is chosen. frappe.is_mobile() (under 768px) is left as
// it is: the lists and forms use it too.
(function () {
	const narrow = () => window.innerWidth < 992;
	const proto = frappe.ui.Sidebar?.prototype;
	if (!proto || proto.at_drawer) return;
	proto.at_drawer = true;

	// (closed to start with on a narrow screen, whatever was last chosen on a wide one)
	const load_state = proto.load_sidebar_state;
	proto.load_sidebar_state = function () {
		load_state.call(this);
		if (narrow()) this.sidebar_expanded = false;
	};

	// (closed: the page scrolls again; Frappe locks it while the drawer is open and, a page chosen, leaves it locked)
	const close = proto.close;
	proto.close = function () {
		const result = close.apply(this, arguments);
		if (narrow()) document.body.style.overflow = "";
		return result;
	};

	// (a page chosen in it: the drawer closed, the page seen)
	frappe.router.on("change", () => {
		const sidebar = frappe.app?.sidebar;
		if (sidebar && narrow() && sidebar.sidebar_expanded) sidebar.close();
	});
})();
