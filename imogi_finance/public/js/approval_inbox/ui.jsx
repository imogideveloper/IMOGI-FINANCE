// Approval inbox: small shared pieces (icons, money / name formats, avatars, status pills).
import React from "react";

export const API = "imogi_finance.approval_inbox";

export const call = (method, args) => frappe.xcall(`${API}.${method}`, args);

// a document's summary, asked once: on a touch / hover of its row already, so it is there when the row opens
const previews = new Map();
export function preview(doctype, name, fresh = false) {
	const key = `${doctype}|${name}`;
	if (fresh || !previews.has(key)) {
		const asked = call("get_preview", { doctype, name });
		asked.catch(() => previews.delete(key));
		previews.set(key, asked);
	}
	return previews.get(key);
}
export const forget_previews = () => previews.clear();

// the short name of each kind (the page's title: "Approval PO")
export const SHORT = {
	"Purchase Order": "PO",
	"Request for Quotation": "Purchase Request",
	"Expense Request": "Expense Request",
	"Administrative Payment Voucher": "Payment Voucher",
	"Transfer Application": "Transfer",
	"Internal Charge": "Internal Charge",
	"Expense Claim": "Expense Claim",
	"Additional Budget Request": "Tambahan Budget",
	"Budget Reclass Request": "Reklas Budget",
};
export const short_of = (doctype) => SHORT[doctype] || doctype;

export const PERIODS = [
	["today", "Hari Ini"],
	["week", "Minggu Ini"],
	["month", "Bulan Ini"],
	["quarter", "Kuartal Ini"],
	["year", "Tahun Ini"],
];

const number = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 0 });
const decimal = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 1 });

// Rp 38.500.000
export const rupiah = (value) => `Rp ${number.format(Math.round(value || 0))}`;

// Rp 38,5 jt (cards and rows)
export function rupiah_short(value) {
	const v = Math.abs(value || 0);
	if (v >= 1e12) return `Rp ${decimal.format(value / 1e12)} T`;
	if (v >= 1e9) return `Rp ${decimal.format(value / 1e9)} M`;
	if (v >= 1e6) return `Rp ${decimal.format(value / 1e6)} jt`;
	if (v >= 1e3) return `Rp ${decimal.format(value / 1e3)} rb`;
	return rupiah(value);
}

export const day_of = (value) => (value ? String(value).slice(0, 10) : "");

// two letters for a person or a company (PT / CV / Tbk left out)
export function initials(name) {
	const words = String(name || "?")
		.replace(/[^\p{L}\p{N} ]/gu, " ")
		.split(/\s+/)
		.filter((w) => w && !/^(pt|cv|tbk|ud|persero)$/i.test(w));
	return ((words[0]?.[0] || "?") + (words[1]?.[0] || "")).toUpperCase();
}

// a soft colour per name, the same each time
const TONES = ["rose", "amber", "sky", "teal", "violet", "lime", "orange", "indigo"];
export function tone(name) {
	let hash = 0;
	for (const ch of String(name || "")) hash = (hash * 31 + ch.charCodeAt(0)) | 0;
	return TONES[Math.abs(hash) % TONES.length];
}

export function Monogram({ name, size = "md" }) {
	return (
		<span className={`imf-ax-mono imf-ax-tone-${tone(name)} imf-ax-mono-${size}`} aria-hidden="true">
			{initials(name)}
		</span>
	);
}

export const STATE = {
	waiting: { label: "Menunggu", long: "Menunggu Approval" },
	approved: { label: "Disetujui", long: "Disetujui" },
	rejected: { label: "Ditolak", long: "Ditolak" },
};

// (a row the user approved / rejected: their own decision, the document may still wait for the next level)
const MINE = { approved: "Anda setujui", rejected: "Anda tolak" };

export function Pill({ state, long, mine }) {
	const s = STATE[state];
	if (!s) return null;
	return <span className={`imf-ax-pill imf-ax-pill-${state}`}>{mine && MINE[state] ? MINE[state] : long ? s.long : s.label}</span>;
}

// the approvers level by level: a circle each, joined; "Menunggu Rudi Hartono · 0/3" under them
export function Progress({ steps }) {
	if (!steps?.length) return <span className="imf-ax-muted">—</span>;
	const approved = steps.filter((s) => s.state === "approved").length;
	const waiting = steps.filter((s) => s.state === "waiting");
	const rejected = steps.find((s) => s.state === "rejected");
	let text;
	if (rejected) text = <>Ditolak <b>{rejected.name}</b></>;
	else if (waiting.length) text = <>Menunggu <b>{waiting.map((s) => s.name).join(", ")}</b></>;
	else text = <>Selesai</>;
	return (
		<div className="imf-ax-progress">
			<div className="imf-ax-chain">
				{steps.map((s, i) => (
					<React.Fragment key={i}>
						{i > 0 && <span className="imf-ax-link" />}
						<span className={`imf-ax-step imf-ax-step-${s.state} imf-ax-tone-${tone(s.name)}`} title={`${s.name} · ${STATE[s.state]?.label || "Berikutnya"}`}>
							{initials(s.name)}
						</span>
					</React.Fragment>
				))}
			</div>
			<div className="imf-ax-progress-text">
				{text} · {approved}/{steps.length}
			</div>
		</div>
	);
}

// lucide-style line icons
const PATHS = {
	pin: <><path d="M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 0 1 16 0Z" /><circle cx="12" cy="10" r="3" /></>,
	calendar: <><rect x="3" y="4" width="18" height="18" rx="2" /><path d="M16 2v4M8 2v4M3 10h18" /></>,
	chevron: <path d="m6 9 6 6 6-6" />,
	back: <path d="M19 12H5m7 7-7-7 7-7" />,
	layers: <><path d="m12 2 10 5-10 5L2 7l10-5Z" /><path d="m2 12 10 5 10-5M2 17l10 5 10-5" /></>,
	clock: <><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h4" /><path d="M14 2v6h6" /><circle cx="16" cy="16" r="5" /><path d="M16 14v2l1 1" /></>,
	check: <><circle cx="12" cy="12" r="9" /><path d="m8 12 3 3 5-6" /></>,
	x: <path d="M18 6 6 18M6 6l12 12" />,
	clipboard: <><rect x="6" y="4" width="12" height="17" rx="2" /><path d="M9 4V3h6v1M9 10h6M9 14h6M9 18h4" /></>,
	search: <><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></>,
	download: <path d="M12 3v12m-5-5 5 5 5-5M5 21h14" />,
	open: <><path d="M14 4h6v6M20 4l-9 9" /><path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5" /></>,
	file: <><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z" /><path d="M14 2v6h6" /></>,
	doc: <><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z" /><path d="M14 2v6h6M8 13h8M8 17h5" /></>,
	truck: <><path d="M3 6h11v10H3zM14 9h4l3 3v4h-7" /><circle cx="7" cy="18" r="2" /><circle cx="17" cy="18" r="2" /></>,
	paperclip: <path d="m21 11-8.5 8.5a5 5 0 0 1-7-7L14 4a3.5 3.5 0 0 1 5 5l-8.5 8.5a2 2 0 0 1-3-3L15 7" />,
};

export function Icon({ name, size = 18 }) {
	return (
		<svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
			strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="imf-ax-icon">
			{PATHS[name]}
		</svg>
	);
}
