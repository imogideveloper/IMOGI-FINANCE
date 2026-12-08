// Copyright (c) 2026, Imogi and contributors
//
// Approval Centre: every kind of request waiting on someone, on one page.
//
// The page shows more than it lets you act on, on purpose. An approver needs their own queue, but a
// manager asking "where is my request stuck?" needs to see the ones waiting on other people too --
// so those are listed and their buttons are disabled, with the reason written on the card rather
// than left for a failed click to explain.

// The sidebar this page belongs to. Opening a Purchase Order from here hands the desk over to
// Buying, and coming back with the browser's Back button re-shows this page without rebuilding the
// sidebar -- so it keeps showing Buying until a full reload. Frappe sets the sidebar when a route is
// *rendered*, and a cached page is not re-rendered, so the page has to ask for its own back.
const IMF_AC_SIDEBAR = 'Imogi Finance';

function imf_ac_restore_sidebar() {
	const sidebar = frappe.app && frappe.app.sidebar;
	if (!sidebar || typeof sidebar.setup !== 'function') return;
	if (sidebar.sidebar_title === IMF_AC_SIDEBAR) return;
	// never ask for a sidebar this user has not been served
	const known = (frappe.boot && frappe.boot.workspace_sidebar_item) || null;
	if (known && !known[IMF_AC_SIDEBAR.toLowerCase()]) return;
	try {
		sidebar.setup(IMF_AC_SIDEBAR);
	} catch (e) {
		// a failed rebuild must not take the page down with it: leave whatever sidebar is up
		console.warn('Approval Centre: sidebar tidak dapat dipulihkan', e);
	}
}

// The approval e-mail links here with ?doc=<name>. Frappe's router does not always hand a
// query parameter over, so both places are read and the first answer wins.
function imf_ac_doc_param() {
	const opts = frappe.route_options || {};
	if (opts.doc) {
		const value = String(opts.doc);
		delete frappe.route_options.doc;
		return value;
	}
	try {
		return new URLSearchParams(window.location.search).get('doc') || '';
	} catch (e) {
		return '';
	}
}

frappe.pages['approval-center'].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __('Approval Centre'),
		single_column: true,
	});
	wrapper.__imf_ac = new ApprovalCenter(page);
	imf_ac_restore_sidebar();
};

frappe.pages['approval-center'].on_page_show = function (wrapper) {
	imf_ac_restore_sidebar();
	// coming back from a document that was just approved, the list should not still show it
	if (wrapper.__imf_ac) wrapper.__imf_ac.load();
};

const IMF_AC_STYLE = `
.imf-ac { --imf-gap: 16px; color: var(--text-color); }
.imf-ac * { box-sizing: border-box; }

.imf-ac-toolbar {
	display: flex; flex-wrap: wrap; gap: 10px; align-items: center;
	margin-bottom: var(--imf-gap);
}
.imf-ac-scope {
	display: inline-flex; background: var(--control-bg, #f4f5f6);
	border: 1px solid var(--border-color, #e2e6ea); border-radius: 8px; padding: 3px; gap: 3px;
}
.imf-ac-scope button {
	border: 0; background: transparent; color: var(--text-muted, #8d99a6);
	font-size: 12px; font-weight: 600; padding: 6px 14px; border-radius: 6px; cursor: pointer;
	white-space: nowrap;
}
.imf-ac-scope button.active {
	background: var(--card-bg, #fff); color: var(--text-color);
	box-shadow: 0 1px 2px rgba(0,0,0,.08);
}
.imf-ac-search { flex: 1 1 220px; min-width: 180px; }
.imf-ac-search input {
	width: 100%; height: 34px; padding: 0 12px; font-size: 13px;
	border: 1px solid var(--border-color, #e2e6ea); border-radius: 8px;
	background: var(--control-bg, #f4f5f6); color: var(--text-color);
}
.imf-ac-search input:focus { outline: none; border-color: var(--primary, #2490ef); background: var(--card-bg, #fff); }

.imf-ac-body { display: grid; grid-template-columns: 252px minmax(0, 1fr); gap: var(--imf-gap); align-items: start; }
.imf-ac-body.no-queues { grid-template-columns: minmax(0, 1fr); }
.imf-ac-body.no-queues .imf-ac-queues { display: none; }
@media (max-width: 860px) { .imf-ac-body { grid-template-columns: 1fr; } }

.imf-ac-queues {
	background: var(--card-bg, #fff); border: 1px solid var(--border-color, #e2e6ea);
	border-radius: 10px; padding: 6px; position: sticky; top: 12px;
}
.imf-ac-queues-title {
	font-size: 10px; letter-spacing: .09em; text-transform: uppercase;
	color: var(--text-muted, #8d99a6); font-weight: 700; padding: 10px 10px 8px;
}
.imf-ac-q {
	display: flex; align-items: center; gap: 9px; width: 100%;
	border: 0; background: transparent; text-align: left; cursor: pointer;
	padding: 9px 11px; border-radius: 7px; color: var(--text-color); font-size: 13px;
	line-height: 1.45;
}
.imf-ac-q:hover { background: var(--control-bg, #f4f5f6); }
.imf-ac-q.active { background: var(--control-bg, #f4f5f6); font-weight: 600; }
.imf-ac-q-label { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.imf-ac-q-count {
	min-width: 22px; height: 20px; padding: 0 6px; border-radius: 10px;
	display: inline-flex; align-items: center; justify-content: center;
	font-size: 11px; font-weight: 700;
	background: var(--control-bg, #eef0f2); color: var(--text-muted, #8d99a6);
}
.imf-ac-q.active .imf-ac-q-count,
.imf-ac-q-count.has { background: var(--primary, #2490ef); color: #fff; }

.imf-ac-list { display: flex; flex-direction: column; gap: 10px; min-width: 0; }
.imf-ac-list-head {
	display: flex; align-items: baseline; justify-content: space-between; gap: 10px;
	padding: 4px 4px 12px;
}
.imf-ac-list-head h3 { font-size: 15px; font-weight: 600; margin: 0; line-height: 1.4; }
.imf-ac-list-head span { font-size: 12px; color: var(--text-muted, #8d99a6); }

.imf-ac-card {
	background: var(--card-bg, #fff); border: 1px solid var(--border-color, #e2e6ea);
	border-radius: 11px; padding: 14px 16px;
	display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 14px; align-items: start;
	transition: border-color .12s ease, box-shadow .12s ease;
}
.imf-ac-card:hover { box-shadow: 0 2px 10px rgba(0,0,0,.06); }
.imf-ac-card.mine { border-left: 3px solid var(--primary, #2490ef); }
.imf-ac-card.busy { opacity: .55; pointer-events: none; }

.imf-ac-top { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 7px; }
.imf-ac-code {
	font-family: var(--font-stack-mono, ui-monospace, SFMono-Regular, Menlo, monospace);
	font-size: 11.5px; color: var(--text-muted, #8d99a6); letter-spacing: .01em;
}
.imf-ac-pill {
	font-size: 10.5px; font-weight: 700; letter-spacing: .03em; text-transform: uppercase;
	padding: 2.5px 8px; border-radius: 20px; white-space: nowrap;
}
.imf-ac-pill.wait { background: rgba(255,167,38,.16); color: #b45309; }
.imf-ac-pill.lvl { background: var(--control-bg, #eef0f2); color: var(--text-muted, #8d99a6); }
.imf-ac-pill.me { background: rgba(36,144,239,.14); color: var(--primary, #2490ef); }

.imf-ac-amount { font-size: 22px; font-weight: 700; letter-spacing: -.3px; line-height: 1.25; }
.imf-ac-amount.none { font-size: 15px; font-weight: 600; color: var(--text-muted, #8d99a6); }
.imf-ac-title { font-size: 13px; color: var(--text-muted, #8d99a6); margin-top: 1px; }

.imf-ac-meta { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
.imf-ac-chip {
	display: inline-flex; align-items: baseline; gap: 5px; max-width: 100%;
	font-size: 11.5px; padding: 3px 9px; border-radius: 6px;
	background: var(--control-bg, #f4f5f6); color: var(--text-color);
}
.imf-ac-chip b { font-weight: 500; color: var(--text-muted, #8d99a6); }
.imf-ac-chip span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.imf-ac-who {
	margin-top: 11px; padding-top: 10px; border-top: 1px solid var(--border-color, #e2e6ea);
	font-size: 12px; color: var(--text-muted, #8d99a6);
	display: flex; flex-wrap: wrap; gap: 4px 14px;
}
.imf-ac-who b { font-weight: 600; color: var(--text-color); }

.imf-ac-actions { display: flex; flex-direction: column; gap: 7px; min-width: 132px; }
@media (max-width: 620px) {
	.imf-ac-card { grid-template-columns: 1fr; }
	.imf-ac-actions { flex-direction: row; flex-wrap: wrap; }
	.imf-ac-actions .imf-ac-btn { flex: 1 1 auto; }
}
.imf-ac-btn {
	height: 34px; padding: 0 14px; border-radius: 7px; font-size: 12.5px; font-weight: 600;
	border: 1px solid transparent; cursor: pointer; white-space: nowrap;
	display: inline-flex; align-items: center; justify-content: center; gap: 6px;
}
.imf-ac-btn:disabled { cursor: not-allowed; opacity: .45; }
.imf-ac-btn.ok { background: var(--primary, #2490ef); color: #fff; }
.imf-ac-btn.ok:hover:not(:disabled) { filter: brightness(.94); }
.imf-ac-btn.no { background: var(--card-bg, #fff); color: #c0392b; border-color: rgba(192,57,43,.3); }
.imf-ac-btn.no:hover:not(:disabled) { background: rgba(192,57,43,.07); }
.imf-ac-btn.go {
	background: var(--card-bg, #fff); color: var(--text-muted, #8d99a6);
	border-color: var(--border-color, #e2e6ea);
}
.imf-ac-btn.go:hover { color: var(--text-color); }

.imf-ac-empty {
	background: var(--card-bg, #fff); border: 1px dashed var(--border-color, #e2e6ea);
	border-radius: 11px; padding: 44px 20px; text-align: center; color: var(--text-muted, #8d99a6);
}
.imf-ac-empty strong { display: block; color: var(--text-color); font-size: 14px; margin-bottom: 4px; }

.imf-ac-skel {
	height: 108px; border-radius: 11px; border: 1px solid var(--border-color, #e2e6ea);
	background: linear-gradient(90deg, var(--card-bg, #fff) 0%, var(--control-bg, #f4f5f6) 50%, var(--card-bg, #fff) 100%);
	background-size: 300% 100%; animation: imf-ac-shine 1.3s ease-in-out infinite;
}
@keyframes imf-ac-shine { 0% { background-position: 150% 0; } 100% { background-position: -50% 0; } }
`;

class ApprovalCenter {
	constructor(page) {
		this.page = page;
		this.scope = 'mine';
		this.focus_doc = imf_ac_doc_param();
		this.queue = '__all__';
		this.search = '';
		this.data = { queues: [], items: [] };

		this.inject_style();
		this.build();
		this.page.set_primary_action(__('Muat Ulang'), () => this.load(), 'refresh');
		this.load();
	}

	inject_style() {
		if (document.getElementById('imf-ac-style')) return;
		const tag = document.createElement('style');
		tag.id = 'imf-ac-style';
		tag.textContent = IMF_AC_STYLE;
		document.head.appendChild(tag);
	}

	build() {
		this.$root = $(`
			<div class="imf-ac">
				<div class="imf-ac-toolbar">
					<div class="imf-ac-scope">
						<button data-scope="mine">${__('Tugas Saya')}</button>
						<button data-scope="all">${__('Semua Dokumen')}</button>
					</div>
					<div class="imf-ac-search">
						<input type="text" placeholder="${__('Cari nomor, supplier, cost center…')}">
					</div>
				</div>
				<div class="imf-ac-body">
					<aside class="imf-ac-queues"></aside>
					<main class="imf-ac-list"></main>
				</div>
			</div>
		`).appendTo(this.page.main);

		this.$queues = this.$root.find('.imf-ac-queues');
		this.$list = this.$root.find('.imf-ac-list');

		this.$root.on('click', '.imf-ac-scope button', (e) => {
			this.scope = $(e.currentTarget).data('scope');
			this.load();
		});

		this.$root.on('click', '[data-scope-switch]', (e) => {
			this.scope = $(e.currentTarget).data('scope-switch');
			this.load();
		});

		this.$root.on('input', '.imf-ac-search input', frappe.utils.debounce((e) => {
			this.search = (e.target.value || '').toLowerCase().trim();
			this.render_list();
		}, 180));

		this.$queues.on('click', '.imf-ac-q', (e) => {
			this.queue = $(e.currentTarget).data('queue');
			this.render_queues();
			this.render_list();
		});

		this.$list.on('click', '[data-act]', (e) => {
			const $btn = $(e.currentTarget);
			this.act($btn.data('doctype'), $btn.data('name'), $btn.data('act'));
		});
	}

	// ----------------------------------------------------------------- data

	async load() {
		this.render_scope();
		this.$list.html(
			Array.from({ length: 3 }, () => '<div class="imf-ac-skel"></div>').join('')
		);
		try {
			this.data = await frappe.xcall(
				'imogi_finance.approval_center.get_overview',
				{ scope: this.scope }
			);
		} catch (err) {
			this.data = { queues: [], items: [] };
		}
		// every queue carries its full count as well as the filtered one, so "Tugas Saya" can tell
		// an empty page apart from an empty system
		const queues = this.data.queues || [];
		this.elsewhere_count = queues.reduce((sum, q) => sum + (q.total - q.mine), 0);

		// a queue that emptied must not leave the list filtered to nothing
		const live = queues.some((q) => q.doctype === this.queue && q.count > 0);
		if (!live) this.queue = '__all__';

		// Arrived from an approval e-mail: show that document. If it is not in this scope it is
		// waiting on someone else, so widen once rather than show an empty page. Widening sets
		// scope to 'all', which is why this cannot loop.
		if (this.focus_doc) {
			const here = (this.data.items || []).some((it) => it.name === this.focus_doc);
			if (!here && this.scope === 'mine') {
				this.scope = 'all';
				return this.load();
			}
			this.search = this.focus_doc.toLowerCase();
			this.$root.find('.imf-ac-search input').val(this.focus_doc);
			this.focus_doc = '';
		}
		this.render_queues();
		this.render_list();
		this.render_count();
	}

	render_count() {
		const n = (this.data.items || []).length;
		const label = this.scope === 'mine'
			? __('{0} dokumen menunggu persetujuan Anda', [n])
			: __('{0} dokumen menunggu persetujuan', [n]);
		this.page.set_indicator(label, n ? 'orange' : 'green');
	}

	render_scope() {
		this.$root.find('.imf-ac-scope button').each((_i, el) => {
			$(el).toggleClass('active', $(el).data('scope') === this.scope);
		});
	}

	// ----------------------------------------------------------------- queues

	render_queues() {
		// Only kinds that actually have something waiting. A column of zeroes is a list of places
		// with nothing in them -- it reads as work and costs a glance each time.
		const queues = (this.data.queues || []).filter((q) => q.count > 0);
		const total = queues.reduce((sum, q) => sum + q.count, 0);

		// nothing anywhere: no point keeping a filter column beside an empty list
		this.$root.find('.imf-ac-body').toggleClass('no-queues', queues.length === 0);
		if (!queues.length) {
			this.$queues.empty();
			return;
		}

		const rows = [this.queue_row('__all__', __('Semua Jenis'), total)];
		queues.forEach((q) => rows.push(this.queue_row(q.doctype, q.label, q.count)));
		this.$queues.html(
			`<div class="imf-ac-queues-title">${__('Antrean')}</div>` + rows.join('')
		);
	}

	queue_row(key, label, count) {
		const active = this.queue === key ? ' active' : '';
		const has = count ? ' has' : '';
		return `
			<button class="imf-ac-q${active}" data-queue="${frappe.utils.escape_html(key)}">
				<span class="imf-ac-q-label">${frappe.utils.escape_html(label)}</span>
				<span class="imf-ac-q-count${has}">${count}</span>
			</button>`;
	}

	// ----------------------------------------------------------------- cards

	visible_items() {
		let items = this.data.items || [];
		if (this.queue !== '__all__') items = items.filter((it) => it.doctype === this.queue);
		if (this.search) {
			const q = this.search;
			items = items.filter((it) =>
				[it.name, it.party, it.cost_center, it.title, it.requested_by_name, it.waiting_for_name, it.label]
					.filter(Boolean)
					.some((v) => String(v).toLowerCase().includes(q))
			);
		}
		return items;
	}

	render_list() {
		const items = this.visible_items();
		const heading = this.queue === '__all__'
			? __('Semua Jenis')
			: (this.data.queues.find((q) => q.doctype === this.queue) || {}).label || this.queue;

		const head = `
			<div class="imf-ac-list-head">
				<h3>${frappe.utils.escape_html(heading)}</h3>
				<span>${__('{0} menunggu', [items.length])}</span>
			</div>`;

		if (!items.length) {
			this.$list.html(head + this.empty_state());
			return;
		}
		this.$list.html(head + items.map((it) => this.card(it)).join(''));
	}

	empty_state() {
		if (this.scope !== 'mine') {
			return `
				<div class="imf-ac-empty">
					<strong>${__('Tidak ada dokumen menunggu')}</strong>
					${__('Semua permintaan sudah diputuskan.')}
				</div>`;
		}

		// Nothing of yours, but something of someone else's: say so and offer the way across,
		// rather than leaving an empty page that looks like the data is missing.
		const elsewhere = this.elsewhere_count;
		if (elsewhere) {
			return `
				<div class="imf-ac-empty">
					<strong>${__('Tidak ada yang menunggu keputusan Anda')}</strong>
					${__('Ada {0} dokumen menunggu orang lain.', [elsewhere])}
					<div style="margin-top:14px">
						<button class="imf-ac-btn go" data-scope-switch="all" style="display:inline-flex">
							${__('Lihat Semua Dokumen')}
						</button>
					</div>
				</div>`;
		}
		return `
			<div class="imf-ac-empty">
				<strong>${__('Tidak ada yang menunggu Anda')}</strong>
				${__('Semua permintaan sudah diputuskan.')}
			</div>`;
	}

	card(it) {
		const esc = frappe.utils.escape_html;
		const amount = it.amount === null || it.amount === undefined
			? `<div class="imf-ac-amount none">${esc(it.label)}</div>`
			: `<div class="imf-ac-amount">${format_currency(it.amount, it.currency)}</div>`;

		const chips = [];
		if (it.date) chips.push(this.chip(__('Tanggal'), frappe.datetime.str_to_user(it.date)));
		if (it.party) chips.push(this.chip(it.party_label || __('Pihak'), it.party));
		if (it.cost_center) chips.push(this.chip(__('Cost Center'), it.cost_center));
		(it.extras || []).forEach((x) => chips.push(this.chip(x.label, x.value)));

		const who = [];
		if (it.waiting_for_name) {
			who.push(it.is_mine
				? `${__('Giliran')} <b>${__('Anda')}</b>`
				: `${__('Menunggu')} <b>${esc(it.waiting_for_name)}</b>`);
		}
		if (it.requested_by_name) who.push(`${__('Diajukan')} <b>${esc(it.requested_by_name)}</b>`);

		const blocked = !it.is_mine;
		const why = blocked
			? (it.waiting_for_name
				? __('Giliran {0}, bukan Anda', [it.waiting_for_name])
				: __('Dokumen ini tidak menunggu keputusan Anda'))
			: '';
		const dis = blocked ? `disabled title="${esc(why)}"` : '';
		const d = esc(it.doctype);
		const n = esc(it.name);

		return `
			<div class="imf-ac-card${it.is_mine ? ' mine' : ''}" data-row="${d}::${n}">
				<div>
					<div class="imf-ac-top">
						<span class="imf-ac-code">${n}</span>
						<span class="imf-ac-pill ${it.is_mine ? 'me' : 'wait'}">${esc(it.label)}</span>
						${it.level ? `<span class="imf-ac-pill lvl">${__('Level {0}', [it.level])}</span>` : ''}
					</div>
					${amount}
					${it.title ? `<div class="imf-ac-title">${esc(it.title)}</div>` : ''}
					<div class="imf-ac-meta">${chips.join('')}</div>
					${who.length ? `<div class="imf-ac-who">${who.map((w) => `<span>${w}</span>`).join('')}</div>` : ''}
				</div>
				<div class="imf-ac-actions">
					<button class="imf-ac-btn ok" data-act="approve" data-doctype="${d}" data-name="${n}" ${dis}>
						${__('Setujui')}
					</button>
					<button class="imf-ac-btn no" data-act="reject" data-doctype="${d}" data-name="${n}" ${dis}>
						${__('Tolak')}
					</button>
					<button class="imf-ac-btn go" data-act="open" data-doctype="${d}" data-name="${n}">
						${__('Buka')}
					</button>
				</div>
			</div>`;
	}

	chip(label, value) {
		return `<span class="imf-ac-chip"><b>${frappe.utils.escape_html(label)}</b>
			<span>${frappe.utils.escape_html(String(value))}</span></span>`;
	}

	// ----------------------------------------------------------------- acting

	act(doctype, name, action) {
		if (action === 'open') {
			frappe.set_route('Form', doctype, name);
			return;
		}
		const item = (this.data.items || []).find((it) => it.doctype === doctype && it.name === name);
		if (!item) return;

		if (action === 'approve') this.confirm_approve(item);
		else this.ask_reason(item);
	}

	confirm_approve(item) {
		const sum = item.amount === null || item.amount === undefined
			? ''
			: `<div style="font-size:20px;font-weight:700;margin:6px 0 2px">${format_currency(item.amount, item.currency)}</div>`;
		frappe.confirm(
			`${__('Setujui dokumen ini?')}
			 <div style="margin-top:10px;padding:10px 12px;background:var(--control-bg,#f4f5f6);border-radius:8px">
				<div style="font-size:12px;color:var(--text-muted,#8d99a6)">${frappe.utils.escape_html(item.label)} · ${frappe.utils.escape_html(item.name)}</div>
				${sum}
			 </div>`,
			() => this.send(item, 'approve')
		);
	}

	ask_reason(item) {
		const dialog = new frappe.ui.Dialog({
			title: __('Tolak {0}', [item.name]),
			fields: [
				{
					fieldtype: 'Small Text',
					fieldname: 'reason',
					label: __('Alasan penolakan'),
					reqd: 1,
					description: __('Alasan ini tercatat di dokumen dan dibaca oleh pengaju.'),
				},
			],
			primary_action_label: __('Tolak Dokumen'),
			primary_action: (values) => {
				dialog.hide();
				this.send(item, 'reject', values.reason);
			},
		});
		dialog.show();
		// the destructive choice should not be the one the eye lands on first
		dialog.get_primary_btn().removeClass('btn-primary').addClass('btn-danger');
	}

	async send(item, action, reason) {
		const $card = this.$list.find(`[data-row="${CSS.escape(item.doctype + '::' + item.name)}"]`);
		$card.addClass('busy');
		try {
			await frappe.xcall('imogi_finance.approval_center.act', {
				doctype: item.doctype,
				name: item.name,
				action,
				reason,
			});
			frappe.show_alert({
				message: action === 'approve'
					? __('{0} disetujui', [item.name])
					: __('{0} ditolak', [item.name]),
				indicator: action === 'approve' ? 'green' : 'red',
			});
			this.load();
		} catch (err) {
			$card.removeClass('busy');
			// frappe has already shown the server's message; reload so the page stops
			// showing something that is no longer true
			this.load();
		}
	}
}
