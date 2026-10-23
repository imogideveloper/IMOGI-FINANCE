// A document's approval as steps (the Approval tab of a document on the approval engine, approval.get_steps):
// each level's approver, and approved (when), waiting (since when it was asked of them, the days), rejected (by
// whom, when, why) or not yet; drawn into its approval_steps field (loaded by doctype_js before its own script).
window.imf_approval_steps = (() => {
	const ICONS = { approved: "check", waiting: "clock", rejected: "x", later: "circle-dashed", skipped: "minus" };

	async function render(frm) {
		const field = frm.fields_dict.approval_steps;
		if (!field) return;
		add_styles();
		if (frm.is_new() || frm.doc.docstatus === 0) {
			field.$wrapper.html(`<div class="imf-as-note">${__("Its approvers are found when it is submitted.")}</div>`);
			return;
		}
		const steps = await frappe.xcall("imogi_finance.approval.get_steps", { doctype: frm.doctype, name: frm.doc.name });
		if (!steps.length) {
			field.$wrapper.html(`<div class="imf-as-note">${__("No approval was needed: no approver's range holds its amount.")}</div>`);
			return;
		}
		const when = (value) => (value ? moment(value).format("D MMM YYYY, HH:mm") : "");
		const text = (step) => {
			if (step.state === "approved") return step.approved_on ? __("Approved {0}", [when(step.approved_on)]) : __("Approved");
			if (step.state === "waiting") {
				const days = moment().startOf("day").diff(moment(step.since).startOf("day"), "days");
				return `${__("Waiting since {0}", [when(step.since)])} · <b>${days === 1 ? __("1 day") : __("{0} days", [days])}</b>`;
			}
			if (step.state === "rejected")
				return `${__("Rejected {0}", [when(step.on)])}${step.reason ? `: <i>${frappe.utils.escape_html(step.reason)}</i>` : ""}`;
			if (step.state === "later") return __("After the level before");
			return __("Not asked");
		};
		field.$wrapper.html(`<ol class="imf-as">${steps
			.map(
				(step) => `<li class="imf-as-step imf-as-${step.state}">
					<span class="imf-as-icon">${frappe.utils.icon(ICONS[step.state] || "circle", "sm")}</span>
					<div class="imf-as-body">
						<div class="imf-as-head">${frappe.utils.escape_html(step.label || __("Level {0}", [step.level]))} · <span title="${frappe.utils.escape_html(step.user)}">${frappe.utils.escape_html(step.name)}</span></div>
						<div class="imf-as-text">${text(step)}</div>
					</div>
				</li>`
			)
			.join("")}</ol>`);
	}

	function add_styles() {
		if (document.getElementById("imf-as-styles")) return;
		$(`<style id="imf-as-styles">
			.imf-as { list-style: none; margin: 0; padding: 0; max-width: 640px; }
			.imf-as-step { position: relative; display: flex; gap: 12px; padding: 0 0 18px; }
			/* the line from one step down to the next */
			.imf-as-step:not(:last-child)::before { content: ""; position: absolute; left: 13px; top: 28px; bottom: 2px; width: 2px;
				background: var(--border-color); }
			.imf-as-approved:not(:last-child)::before { background: var(--green-300, #86efac); }
			.imf-as-icon { flex: none; width: 28px; height: 28px; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center;
				border: 2px solid var(--border-color); background: var(--fg-color); color: var(--text-muted); }
			.imf-as-icon .icon { margin: 0 !important; stroke: currentColor; }
			.imf-as-approved .imf-as-icon { border-color: var(--green-500, #22c55e); background: var(--green-500, #22c55e); color: #fff; }
			.imf-as-waiting .imf-as-icon { border-color: var(--orange-400, #fb923c); color: var(--orange-500, #f97316); background: var(--bg-orange, #fff7ed); }
			.imf-as-rejected .imf-as-icon { border-color: var(--red-500, #ef4444); background: var(--red-500, #ef4444); color: #fff; }
			.imf-as-body { padding-top: 3px; min-width: 0; }
			.imf-as-head { font-weight: 500; color: var(--heading-color); }
			.imf-as-text { color: var(--text-muted); font-size: var(--text-sm); margin-top: 2px; }
			.imf-as-waiting .imf-as-text { color: var(--orange-600, #ea580c); }
			.imf-as-rejected .imf-as-text { color: var(--red-600, #dc2626); }
			.imf-as-note { color: var(--text-muted); }
		</style>`).appendTo(document.head);
	}

	return render;
})();
