// Approval Inbox: the user's queue of documents waiting for their approval and what they approved / rejected, one
// document opened at /app/approval-inbox/<doctype>/<name> (the same page, shown again). Drawn in React
// (public/js/approval_inbox.bundle.jsx); server: imogi_finance/approval_inbox.py.
frappe.pages["approval-inbox"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Approval"), single_column: true });
	wrapper.inbox_root = $('<div class="imf-ax-root"></div>').appendTo(page.main).get(0);
};

frappe.pages["approval-inbox"].on_page_show = function (wrapper) {
	frappe.require("approval_inbox.bundle.jsx").then(() => imogi_finance.approval_inbox.render(wrapper.inbox_root));
};
