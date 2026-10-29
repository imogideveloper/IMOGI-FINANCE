// Approval inbox: one document. Its approval box (the total, Approve / Reject: the reason asked then) when it waits
// for the user,
// its facts, its lines, its budget before / after, its attachments and its approval level by level.
import React, { useEffect, useState } from "react";
import { Icon, Pill, STATE, call, day_of, preview, rupiah, short_of, Monogram } from "./ui.jsx";
import DocumentView from "./document_view.jsx";
import Attachments from "./attachments.jsx";

const KIND_ICON = { "Purchase Order": "truck", "Request for Quotation": "truck" };

const quantity = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 3 });

// what the list already knows of the document: shown while its summary is asked
const from_row = (row) =>
	row && {
		label: row.document_type,
		title: row.title,
		amount: row.amount,
		status: row.state === "waiting" ? "waiting" : null,
		mine: row.state === "waiting",
		steps: row.steps || [],
		partial: true,
	};

export default function InboxDetail({ doctype, name, row, back, after_action }) {
	const [loaded, setDoc] = useState(null);
	const [error, setError] = useState(null);
	const [busy, setBusy] = useState(null);

	useEffect(() => {
		let live = true;
		setDoc(null);
		setError(null);
		preview(doctype, name)
			.then((d) => live && setDoc(d))
			.catch(() => live && setError("Dokumen tidak bisa dibuka (tidak ada atau Anda tidak punya akses)."));
		return () => (live = false);
	}, [doctype, name]);

	const short = short_of(doctype);
	const doc = loaded || from_row(row);

	// a rejection: its reason asked first (required)
	function act(action) {
		if (action === "approve") return send(action, null);
		frappe.prompt(
			{ fieldname: "reason", fieldtype: "Small Text", label: "Alasan penolakan", reqd: 1 },
			({ reason }) => send(action, reason),
			`Tolak ${name}`,
			"Tolak"
		);
	}

	async function send(action, reason) {
		setBusy(action);
		try {
			await call("act", { doctype, name, action, reason });
			preview(doctype, name, true);
			frappe.show_alert({ message: `${name} ${action === "approve" ? "disetujui" : "ditolak"}`, indicator: action === "approve" ? "green" : "red" });
			after_action();
		} catch (e) {
			setBusy(null);
		}
	}

	return (
		<div className="imf-ax imf-ax-detail">
			<button className="imf-ax-back" onClick={back}>
				<Icon name="back" /> Kembali ke Daftar Approval
			</button>
			{error && <div className="imf-ax-empty">{error}</div>}
			{!doc && !error && <div className="imf-ax-empty">Memuat…</div>}
			{doc && (
				<>
					<div className="imf-ax-dhead">
						<h1 className="imf-ax-dname">
							<Icon name={KIND_ICON[doctype] || "doc"} size={26} />
							{name}
						</h1>
						{doc.status && <Pill state={doc.status} long />}
						<div className="imf-ax-dactions">
							{loaded?.can_print && (
								<a className="imf-ax-btn" target="_blank" rel="noopener"
									href={`/printview?doctype=${encodeURIComponent(doctype)}&name=${encodeURIComponent(name)}&trigger_print=1`}>
									<Icon name="download" /> Cetak {short}
								</a>
							)}
							<a className="imf-ax-btn" href={frappe.utils.get_form_link(doctype, name)}>
								<Icon name="open" /> Buka Dokumen
							</a>
						</div>
					</div>

					<div className="imf-ax-dgrid">
						<aside className="imf-ax-dside">
							<Decision doc={doc} short={short} busy={busy} act={act} />
							<Steps steps={doc.steps} />
						</aside>

						<div className="imf-ax-dmain">
							{doc.partial && <section className="imf-ax-panel imf-ax-loading">Memuat data {short}…</section>}
							{/* (what the approver checks against: first) */}
							<Attachments files={doc.attachments} />
							{/* a Purchase Order / an Expense Request: the whole document */}
							{doc.document && <DocumentView data={doc.document} />}
							{!doc.partial && !doc.document && (
							<section className="imf-ax-panel">
								<h2>Data {doc.label}</h2>
								<dl className="imf-ax-facts">
									{doc.facts.map((f) => (
										<React.Fragment key={f.label}>
											<dt>{f.label}</dt>
											<dd>{f.value}</dd>
										</React.Fragment>
									))}
								</dl>
								{doc.texts
									.filter((t) => t.text !== doc.title)
									.map((t) => (
										<div className="imf-ax-text" key={t.label}>
											<span>{t.label}</span>
											<p>{t.text}</p>
										</div>
									))}
							</section>
							)}

							{!doc.document && doc.lines?.rows?.length > 0 && (
								<section className="imf-ax-panel">
									<h2>Item ({doc.lines.count})</h2>
									<ul className="imf-ax-lines">
										{doc.lines.rows.map((line, i) => (
											<li key={i}>
												<div>
													<b>{line.title}</b>
													<span className="imf-ax-muted">
														{[...line.sub, line.qty ? `${quantity.format(line.qty)} ${line.uom || ""}`.trim() : null]
															.filter(Boolean)
															.join(" · ")}
													</span>
												</div>
												<b className="imf-ax-num">{rupiah(line.amount)}</b>
											</li>
										))}
									</ul>
									{doc.lines.more > 0 && <div className="imf-ax-muted imf-ax-more">+{doc.lines.more} item lagi di dokumen</div>}
									<div className="imf-ax-lines-total">
										<span>Total</span>
										<b className="imf-ax-num">{rupiah(doc.amount)}</b>
									</div>
								</section>
							)}

						</div>
					</div>
				</>
			)}
		</div>
	);
}

function Decision({ doc, short, busy, act }) {
	if (!doc.mine) {
		const waiting = doc.steps.filter((s) => s.state === "waiting");
		return (
			<section className={`imf-ax-decide imf-ax-decide-${doc.status}`}>
				<div className="imf-ax-decide-head">
					<Icon name={doc.status === "approved" ? "check" : doc.status === "rejected" ? "x" : "clock"} size={22} />
					<div>
						<b>
							{doc.status === "waiting" && waiting.length
								? `Menunggu ${waiting.map((s) => s.name).join(", ")}`
								: `${short} ini ${(STATE[doc.status]?.label || doc.status || "").toLowerCase()}`}
						</b>
						<span>Total {short} <strong>{rupiah(doc.amount)}</strong></span>
					</div>
				</div>
			</section>
		);
	}
	return (
		<section className="imf-ax-decide">
			<div className="imf-ax-decide-head">
				<Icon name="clock" size={22} />
				<div>
					<b>{short} ini menunggu persetujuan Anda</b>
					<span>Total {short} <strong>{rupiah(doc.amount)}</strong></span>
				</div>
			</div>
			<div className="imf-ax-decide-actions">
				<button className="imf-ax-btn imf-ax-primary imf-ax-lg" onClick={() => act("approve")} disabled={!!busy}>
					{busy === "approve" ? "Menyetujui…" : "Setujui"}
				</button>
				<button className="imf-ax-btn imf-ax-danger imf-ax-lg" onClick={() => act("reject")} disabled={!!busy}>
					{busy === "reject" ? "Menolak…" : "Tolak"}
				</button>
			</div>
		</section>
	);
}

const STEP_TEXT = { approved: "Disetujui", waiting: "Menunggu", rejected: "Ditolak", later: "Berikutnya", skipped: "Dilewati" };

function Steps({ steps }) {
	if (!steps?.length) return null;
	return (
		<section className="imf-ax-panel">
			<h2>Alur Approval</h2>
			<ol className="imf-ax-steps">
				{steps.map((s, i) => (
					<li key={i} className={`imf-ax-steps-${s.state}`}>
						<Monogram name={s.name} size="sm" />
						<div>
							<b>{s.name}</b>
							<span className="imf-ax-muted">
								{[s.label || (s.level ? `Level ${s.level}` : `Level ${i + 1}`), STEP_TEXT[s.state] || s.state].join(" · ")}
								{s.approved_on ? ` ${day_of(s.approved_on)}` : s.on ? ` ${day_of(s.on)}` : ""}
							</span>
							{s.reason && <p className="imf-ax-reason">“{s.reason}”</p>}
						</div>
					</li>
				))}
			</ol>
		</section>
	);
}
