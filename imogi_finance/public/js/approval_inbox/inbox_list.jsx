// Approval inbox: the list. The user's own queue (waiting, whenever it came) and what they approved / rejected in
// the period, by kind and branch; four cards (all / waiting / approved / rejected) choose which is listed. Several
// waiting ones can be approved at once (desktop).
import React, { useMemo, useState } from "react";
import { Icon, Monogram, Pill, Progress, PERIODS, call, day_of, preview, rupiah, rupiah_short, short_of } from "./ui.jsx";

const CARDS = [
	["all", "Semua", "layers"],
	["waiting", "Menunggu", "clock"],
	["approved", "Disetujui", "check"],
	["rejected", "Ditolak", "x"],
];

const sum = (rows) => rows.reduce((total, row) => total + (row.amount || 0), 0);

export default function InboxList({ data, loading, period, setPeriod, filters, setFilters, open, reload }) {
	const [checked, setChecked] = useState(new Set());
	const [busy, setBusy] = useState(false);
	const { kind, branch, card, text } = filters;
	const set = (patch) => setFilters({ ...filters, ...patch });

	const all = useMemo(() => [...(data?.pending || []), ...(data?.done || [])], [data]);
	const kinds = useMemo(() => [...new Set(all.map((r) => r.document_type))].sort((a, b) => short_of(a).localeCompare(short_of(b))), [all]);
	const branches = useMemo(() => [...new Set(all.map((r) => r.cost_center_short).filter(Boolean))].sort(), [all]);

	// kind, branch and words narrow everything (cards too); the card chooses which ones are listed
	const scoped = useMemo(() => {
		const words = text.trim().toLowerCase();
		return all.filter(
			(r) =>
				(!kind || r.document_type === kind) &&
				(!branch || r.cost_center_short === branch) &&
				(!words ||
					[r.document, r.title, r.requested_by_name, r.cost_center_short, short_of(r.document_type)]
						.join(" ")
						.toLowerCase()
						.includes(words))
		);
	}, [all, kind, branch, text]);
	const by_state = (state) => scoped.filter((r) => r.state === state);
	const waiting = by_state("waiting");
	const rows = card === "all" ? scoped : by_state(card);
	const noun = kind ? short_of(kind) : "dokumen";
	const oldest = Math.max(0, ...waiting.map((r) => r.days || 0));
	const period_label = (PERIODS.find(([key]) => key === period)?.[1] || "").toLowerCase();

	const hints = {
		all: `Menunggu + diproses ${period_label}`,
		waiting: waiting.length ? (oldest ? `Paling lama ${oldest} hari` : "Paling lama hari ini") : "Tidak ada antrean",
		approved: `Oleh Anda, ${period_label}`,
		rejected: `Oleh Anda, ${period_label}`,
	};
	const card_rows = { all: scoped, waiting, approved: by_state("approved"), rejected: by_state("rejected") };

	const picked = waiting.filter((r) => checked.has(key_of(r)));
	const toggle = (row) => {
		const next = new Set(checked);
		next.has(key_of(row)) ? next.delete(key_of(row)) : next.add(key_of(row));
		setChecked(next);
	};
	const shown_waiting = rows.filter((r) => r.state === "waiting");
	const all_checked = shown_waiting.length > 0 && shown_waiting.every((r) => checked.has(key_of(r)));
	const toggle_all = () => setChecked(all_checked ? new Set() : new Set(shown_waiting.map(key_of)));

	function approve_picked() {
		frappe.confirm(`Setujui ${picked.length} ${noun} sekaligus (total ${rupiah(sum(picked))})?`, async () => {
			setBusy(true);
			try {
				const results = await call("act_many", {
					documents: picked.map((r) => ({ doctype: r.document_type, name: r.document })),
				});
				const failed = results.filter((r) => !r.ok);
				const done = results.length - failed.length;
				if (done) frappe.show_alert({ message: `${done} disetujui`, indicator: "green" });
				if (failed.length)
					frappe.msgprint({
						title: "Sebagian gagal disetujui",
						indicator: "red",
						message: failed.map((r) => `<b>${frappe.utils.escape_html(r.name)}</b>: ${frappe.utils.escape_html(r.error)}`).join("<br>"),
					});
				setChecked(new Set());
				reload();
			} finally {
				setBusy(false);
			}
		});
	}

	return (
		<div className="imf-ax">
			<div className="imf-ax-toolbar">
				<label className="imf-ax-select">
					<Icon name="pin" />
					<select value={branch} onChange={(e) => set({ branch: e.target.value })} aria-label="Cabang">
						<option value="">Semua Cabang</option>
						{branches.map((b) => (
							<option key={b} value={b}>{b}</option>
						))}
					</select>
				</label>
				<label className="imf-ax-search">
					<Icon name="search" />
					<input type="search" value={text} placeholder="Cari nomor, vendor, pengaju…" onChange={(e) => set({ text: e.target.value })} />
				</label>
				<label className="imf-ax-select imf-ax-period">
					<Icon name="calendar" />
					<select value={period} onChange={(e) => setPeriod(e.target.value)} aria-label="Periode">
						{PERIODS.map(([key, label]) => (
							<option key={key} value={key}>{label}</option>
						))}
					</select>
				</label>
			</div>

			<h1 className="imf-ax-title">
				Approval{" "}
				<label className="imf-ax-kind">
					<select value={kind} onChange={(e) => set({ kind: e.target.value })} aria-label="Jenis dokumen">
						<option value="">Semua Jenis</option>
						{kinds.map((k) => (
							<option key={k} value={k}>{short_of(k)}</option>
						))}
					</select>
					<Icon name="chevron" size={22} />
				</label>
			</h1>

			<div className={`imf-ax-banner ${waiting.length ? "" : "imf-ax-banner-clear"}`}>
				<span className="imf-ax-banner-icon">
					<Icon name={waiting.length ? "clipboard" : "check"} size={20} />
				</span>
				<div className="imf-ax-banner-text">
					{waiting.length ? (
						<>
							<b>{waiting.length} {noun} menunggu persetujuan Anda</b>
							<span>
								Total {rupiah_short(sum(waiting))} · {oldest ? `paling lama ${oldest} hari` : "semua masuk hari ini"}
							</span>
						</>
					) : (
						<>
							<b>Tidak ada {noun} yang menunggu persetujuan Anda</b>
							<span>Antrean bersih. Yang sudah diproses ada di kartu Disetujui dan Ditolak.</span>
						</>
					)}
				</div>
				{waiting.length > 0 && (
					<button className="imf-ax-btn" onClick={() => setFilters({ kind: "", branch: "", text: "", card: "waiting" })}>
						Tampilkan semua antrean
					</button>
				)}
			</div>

			<div className="imf-ax-cards" role="tablist">
				{CARDS.map(([key, label, icon]) => (
					<button key={key} role="tab" aria-selected={card === key} className={`imf-ax-card ${card === key ? "imf-ax-on" : ""}`}
						onClick={() => set({ card: key })}>
						<span className="imf-ax-card-head"><Icon name={icon} />{label}</span>
						<span className="imf-ax-card-count">{card_rows[key].length}</span>
						<span className="imf-ax-card-sum">{rupiah_short(sum(card_rows[key]))}</span>
						<span className="imf-ax-card-hint">{hints[key]}</span>
					</button>
				))}
			</div>

			{picked.length > 0 && (
				<div className="imf-ax-bulk">
					<span><b>{picked.length}</b> dipilih · {rupiah(sum(picked))}</span>
					<button className="imf-ax-btn" onClick={() => setChecked(new Set())} disabled={busy}>Batal</button>
					<button className="imf-ax-btn imf-ax-primary" onClick={approve_picked} disabled={busy}>
						{busy ? "Menyetujui…" : `Setujui ${picked.length}`}
					</button>
				</div>
			)}

			<div className="imf-ax-table">
				<div className="imf-ax-row imf-ax-head">
					<span className="imf-ax-c-check">
						{shown_waiting.length > 0 && <input type="checkbox" checked={all_checked} onChange={toggle_all} aria-label="Pilih semua yang menunggu" />}
					</span>
					<span>{kind ? kind : "Dokumen"}</span>
					<span>Diajukan</span>
					<span>Progres Approval</span>
					<span />
					<span className="imf-ax-right">Total</span>
				</div>
				{loading && !data && <div className="imf-ax-empty">Memuat…</div>}
				{data && !rows.length && (
					<div className="imf-ax-empty">
						{card === "waiting" ? "Tidak ada yang menunggu persetujuan Anda." : "Tidak ada dokumen di sini untuk filter dan periode ini."}
					</div>
				)}
				{rows.map((row) => (
					<Row key={`${key_of(row)}-${row.state}`} row={row} show_kind={!kind} checked={checked.has(key_of(row))} toggle={toggle} open={open} />
				))}
			</div>
		</div>
	);
}

const key_of = (row) => `${row.document_type}|${row.document}`;

function Row({ row, show_kind, checked, toggle, open }) {
	const waiting = row.state === "waiting";
	const go = () => open(row.document_type, row.document, row);
	const warm = () => preview(row.document_type, row.document);
	// (each part whole, a line breaking between them only; the branch is in the card's foot on a phone)
	const meta = [
		show_kind && [short_of(row.document_type)],
		[row.document],
		row.cost_center_short && [row.cost_center_short, "imf-ax-desk-part"],
		row.lines_count && [`${row.lines_count} item`],
	].filter(Boolean);
	return (
		<div className={`imf-ax-row imf-ax-item ${waiting ? "imf-ax-waiting" : ""}`} onClick={go} onPointerDown={warm} onMouseEnter={warm}>
			<span className="imf-ax-c-check" onClick={(e) => e.stopPropagation()}>
				{waiting && <input type="checkbox" checked={checked} onChange={() => toggle(row)} aria-label={`Pilih ${row.document}`} />}
			</span>
			<span className="imf-ax-c-doc">
				<Monogram name={row.title || row.document} />
				<span className="imf-ax-doc-text">
					<b>{row.title || row.document}</b>
					<span className="imf-ax-muted imf-ax-meta">
						{meta.map(([text, cls], i) => (
							<span key={i} className={cls}>{text}</span>
						))}
					</span>
				</span>
			</span>
			<span className="imf-ax-c-by">
				<span>{day_of(row.since)}</span>
				<span className="imf-ax-muted">{row.requested_by_name}</span>
			</span>
			<span className="imf-ax-c-progress">
				<Progress steps={row.steps} />
			</span>
			<span className="imf-ax-c-state">
				<Pill state={row.state} mine />
			</span>
			<span className="imf-ax-c-total">
				<b>{rupiah_short(row.amount)}</b>
				<button className={`imf-ax-btn imf-ax-sm ${waiting ? "imf-ax-primary" : ""}`} onClick={(e) => (e.stopPropagation(), go())}>
					<span className="imf-ax-desk">{waiting ? "Tinjau" : "Lihat"}</span>
					<span className="imf-ax-phone">{waiting ? "Tinjau & Setujui" : "Lihat Detail"}</span>
				</button>
			</span>
			<span className="imf-ax-c-foot imf-ax-muted">
				{[day_of(row.since), row.cost_center_short, row.requested_by_name].filter(Boolean).join(" · ")}
			</span>
		</div>
	);
}
