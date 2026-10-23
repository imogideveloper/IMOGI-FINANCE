// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

// Budget Control Settings as a settings page (Microsoft Fluent 2's settings cards, as Windows' Settings): groups
// under small headings, a card per setting (its icon, name and one line of what it does on the left, its control
// on the right): the checks, the requests in use, the exception, then a new plan's default control actions. The fields stay the document's (hidden checks drawn
// as switches; the role's own Link control and the Control Action table moved into their cards).
const IMF_BCS_GROUPS = [
	{
		title: "Budget check on submit",
		cards: [
			{
				field: "check_expense_request",
				icon: "file-text",
				title: "Expense Request",
				text: "Each line is checked against its budget when the request is submitted.",
			},
			{
				field: "check_payment_voucher",
				icon: "wallet",
				title: "Payment Voucher",
				text: "Money paid out (Pay) is checked against its budget when the voucher is submitted.",
			},
		],
	},
	{
		title: "Budget requests in use",
		cards: [
			{
				field: "enable_additional_budget",
				icon: "circle-plus",
				title: "Additional Budget Request",
				text: "Adds to a budget mid-year, with approval. Off: its menu is hidden and no new request can be made.",
			},
			{
				field: "enable_budget_reclass",
				icon: "arrow-left-right",
				title: "Budget Reclass Request",
				text: "Moves budget between cost centers or accounts, with approval. Off: its menu is hidden and no new request can be made.",
			},
		],
	},
	{ title: "Exception", slot: "role" },
	{ title: "Default control action", slot: "matrix" },
];

frappe.ui.form.on("Budget Control Settings", {
	refresh(frm) {
		imf_bcs_styles();
		imf_bcs_render(frm);
	},
	budget_override_role: (frm) => imf_bcs_holders(frm),
});

function imf_bcs_render(frm) {
	const field = frm.fields_dict.settings_html;
	if (!field) return;
	// (the moved controls kept out of the way while the cards are drawn anew: .html() would drop their events)
	const role = frm.fields_dict.budget_override_role.$wrapper.detach();
	const matrix = frm.fields_dict.control_matrix.$wrapper.detach();
	const icon = (name) => `<span class="imf-sc-icon">${frappe.utils.icon(name, "md")}</span>`;
	const head = (card) => `${icon(card.icon)}<div class="imf-sc-text"><div class="imf-sc-title">${__(card.title)}</div><div class="imf-sc-desc">${__(card.text)}</div></div>`;
	const html = IMF_BCS_GROUPS.map((group) => {
		let body;
		if (group.slot === "matrix") {
			body = `<div class="imf-sc imf-sc-block">
				<div class="imf-sc-row">${head({
					icon: "sliders-horizontal",
					title: "New Budget Plans start with",
					text: "What happens when a budget is exceeded, per document kind. Get Existing Budgets takes the budgets' own instead.",
				})}</div>
				<div class="imf-sc-body" data-slot="matrix"></div>
			</div>`;
		} else if (group.slot === "role") {
			body = `<div class="imf-sc imf-sc-block">
				<div class="imf-sc-row">${head({
					icon: "shield-check",
					title: "Budget Override Role",
					text: "Users with this role can still submit when a budget says Stop: they are warned instead. Expense Requests, Payment Vouchers and ERPNext's own checks (Purchase Order, Invoice, Journal).",
				})}<div class="imf-sc-control" data-slot="role"></div></div>
				<div class="imf-sc-foot" data-slot="holders"></div>
			</div>`;
		} else {
			body = group.cards
				.map(
					(card) => `<div class="imf-sc"><div class="imf-sc-row">${head(card)}
						<label class="imf-sw"><span class="imf-sw-state"></span><input type="checkbox" data-field="${card.field}"><span class="imf-sw-track"></span></label>
					</div></div>`
				)
				.join("");
		}
		return `<div class="imf-sg"><div class="imf-sg-title">${__(group.title)}</div>${body}</div>`;
	}).join("");
	field.$wrapper.html(`<div class="imf-bcs">${html}</div>`);
	field.$wrapper.find('[data-slot="role"]').append(role);
	field.$wrapper.find('[data-slot="matrix"]').append(matrix);
	imf_control_matrix(frm);
	// the switches: the hidden checks' values, set as they are flipped
	field.$wrapper.find(".imf-sw input").each((_, input) => {
		const set = () => {
			input.checked = !!frm.doc[input.dataset.field];
			$(input).siblings(".imf-sw-state").text(input.checked ? __("On") : __("Off"));
		};
		set();
		$(input).on("change", async () => {
			await frm.set_value(input.dataset.field, input.checked ? 1 : 0);
			set();
		});
	});
	imf_bcs_holders(frm);
}

// who has the role: their names, or none yet; the role profiles that give it, and the warning that a role added
// by hand to a user of a profile is lost when the user is saved
async function imf_bcs_holders(frm) {
	const $foot = frm.fields_dict.settings_html.$wrapper.find('[data-slot="holders"]');
	if (!$foot.length) return;
	const role = frm.doc.budget_override_role;
	if (!role) {
		$foot.html(`<span class="imf-sc-muted">${__("No role chosen: a Stop stops everyone.")}</span>`);
		return;
	}
	const { users, profiles } = await frappe.xcall(
		"imogi_finance.imogi_finance.doctype.budget_control_settings.budget_control_settings.get_role_holders",
		{ role }
	);
	if (frm.doc.budget_override_role !== role) return;
	const people = users.length
		? `${frappe.utils.icon("users", "sm")} <span>${__("{0} with this role:", [users.length === 1 ? __("1 user") : __("{0} users", [users.length])])}</span> ${users
				.map((user) => `<a class="imf-sc-chip" href="/desk/user/${encodeURIComponent(user.name)}" title="${frappe.utils.escape_html(user.name)}">${frappe.utils.escape_html(user.full_name || user.name)}</a>`)
				.join("")}`
		: `${frappe.utils.icon("users", "sm")} <span class="imf-sc-muted">${__("No user has this role yet: give it on the User form.")}</span>`;
	const via = profiles.length ? `<div class="imf-sc-muted">${__("Also given by role profile: {0}", [profiles.map((p) => frappe.utils.escape_html(p)).join(", ")])}</div>` : "";
	$foot.html(`<div class="imf-sc-people">${people}</div>${via}
		<div class="imf-sc-note">${frappe.utils.icon("info", "sm")} <span>${__(
			"A user with a role profile gets its roles each time the user is saved: give the role through the profile, or it is removed."
		)}</span></div>`);
}

function imf_bcs_styles() {
	if (document.getElementById("imf-bcs-styles")) return;
	$(`<style id="imf-bcs-styles">
		/* the page: the cards' section alone (the others' fields are in the cards), no label column */
		[data-page-route="Budget Control Settings"] .form-layout .form-section:not(:has([data-fieldname="settings_html"])) { display: none; }
		[data-page-route="Budget Control Settings"] .form-section:has([data-fieldname="settings_html"]) { border-bottom: none; }
		.imf-bcs { max-width: 920px; margin: 0 auto; padding: 4px 0 8px; }
		/* a group: its small heading, its cards 4px apart */
		.imf-sg + .imf-sg { margin-top: 24px; }
		.imf-sg-title { font-size: var(--text-base); font-weight: 600; color: var(--heading-color); margin: 0 0 8px 2px; }
		.imf-sc { background: var(--fg-color); border: 1px solid var(--border-color); border-radius: 8px; }
		.imf-sc + .imf-sc { margin-top: 4px; }
		.imf-sc-row { display: flex; align-items: center; gap: 16px; padding: 14px 16px; min-height: 68px; }
		.imf-sc-icon { flex: none; width: 32px; height: 32px; display: inline-flex; align-items: center; justify-content: center;
			border-radius: 8px; background: var(--at-sidebar-active-bg, var(--subtle-fg)); color: var(--blue-600, #2563eb); }
		.imf-sc-icon .icon { stroke: currentColor; }
		.imf-sc-text { flex: 1; min-width: 0; }
		.imf-sc-title { font-size: var(--text-base); font-weight: 500; color: var(--heading-color); }
		.imf-sc-desc { font-size: var(--text-sm); color: var(--text-muted); margin-top: 2px; line-height: 1.45; }
		.imf-sc-body { padding: 0 16px 14px 64px; }
		.imf-sc-body .frappe-control { margin: 0; }
		/* the role's own Link control, without its label and help (the card says it) */
		.imf-sc-control { flex: none; width: 240px; }
		.imf-sc-control .frappe-control { margin: 0; width: 100%; max-width: none !important; }
		.imf-sc-control input.form-control { width: 100% !important; max-width: none !important; }
		.imf-sc-control :is(.clearfix, .control-label, .help-box, .help) { display: none !important; }
		.imf-sc-control .form-group { margin: 0; display: block !important; width: 100%; }
		.imf-sc-control :is(.control-input-wrapper, .control-input, .link-field, .awesomplete) { width: 100% !important; max-width: none !important; flex: 1; }
		/* (icons where they are put: a global rule pushes them right) */
		.imf-bcs .icon { margin: 0 !important; }
		.imf-sc-foot { border-top: 1px solid var(--border-color); padding: 10px 16px 12px 64px; font-size: var(--text-sm); }
		.imf-sc-foot > div + div { margin-top: 6px; }
		.imf-sc-people { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; color: var(--text-color); }
		.imf-sc-chip { display: inline-block; padding: 1px 8px; border-radius: 999px; background: var(--subtle-fg); color: var(--text-color);
			font-size: var(--text-sm); white-space: nowrap; }
		.imf-sc-chip:hover { background: var(--bg-blue); text-decoration: none; }
		.imf-sc-muted { color: var(--text-muted); }
		.imf-sc-note { display: flex; align-items: flex-start; gap: 6px; color: var(--text-muted); }
		.imf-sc-note .icon { flex: none; margin-top: 2px; }
		/* the switch (Fluent's toggle): its state's word on its left, a pill with a knob, the accent when on */
		.imf-sw { flex: none; display: inline-flex; align-items: center; gap: 10px; margin: 0; cursor: pointer; }
		.imf-sw input { position: absolute; opacity: 0; width: 1px; height: 1px; }
		.imf-sw-state { min-width: 22px; text-align: right; font-size: var(--text-sm); color: var(--text-color); }
		.imf-sw-track { position: relative; width: 40px; height: 20px; border-radius: 10px; border: 1px solid var(--gray-500, #6b7280);
			background: transparent; transition: background 0.15s ease, border-color 0.15s ease; }
		.imf-sw-track::after { content: ""; position: absolute; top: 3px; left: 3px; width: 12px; height: 12px; border-radius: 50%;
			background: var(--gray-600, #4b5563); transition: transform 0.15s ease, background 0.15s ease; }
		.imf-sw input:checked + .imf-sw-track { background: var(--blue-600, #2563eb); border-color: var(--blue-600, #2563eb); }
		.imf-sw input:checked + .imf-sw-track::after { transform: translateX(20px); background: #fff; }
		.imf-sw input:focus-visible + .imf-sw-track { outline: 2px solid var(--blue-400, #60a5fa); outline-offset: 2px; }
		.imf-sw:hover .imf-sw-track::after { transform: scale(1.15); }
		.imf-sw:hover input:checked + .imf-sw-track::after { transform: translateX(20px) scale(1.15); }
		@media (max-width: 640px) {
			.imf-sc-row { flex-wrap: wrap; }
			.imf-sc-control { width: 100%; }
			.imf-sc-body, .imf-sc-foot { padding-left: 16px; }
		}
	</style>`).appendTo(document.head);
}
