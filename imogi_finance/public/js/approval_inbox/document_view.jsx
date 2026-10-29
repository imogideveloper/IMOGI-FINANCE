// Approval inbox: a whole document (a Purchase Order, an Expense Request) as its form has it, read only: its
// sections of fields, its lines (a table; cards on a phone), its taxes and totals, then the rest (other information,
// payment schedule, addresses, terms). Server: approval_inbox.document().
import React from "react";
import { rupiah } from "./ui.jsx";

const quantity = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 3 });
const percent = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 2 });

export default function DocumentView({ data }) {
	return (
		<>
			{data.head.map((section) => (
				<Fields key={section.title} section={section} />
			))}
			<Lines lines={data.lines} taxes={data.taxes} totals={data.totals} />
			{data.schedule?.length > 0 && <Schedule rows={data.schedule} />}
			{data.tail.map((section) => (
				<Fields key={section.title} section={section} />
			))}
		</>
	);
}

function value_of(field) {
	if (field.kind === "check")
		return (
			<span className={`imf-ax-switch ${field.value ? "imf-ax-switch-on" : ""}`} role="img" aria-label={field.value ? "Ya" : "Tidak"}>
				<span />
			</span>
		);
	if (field.kind === "money") return rupiah(field.value);
	return String(field.value);
}

function Fields({ section }) {
	const wide = section.fields.some((f) => ["address", "text"].includes(f.kind));
	return (
		<section className="imf-ax-panel">
			<h2>{section.title}</h2>
			<dl className={`imf-ax-form ${wide ? "imf-ax-form-wide" : ""}`}>
				{section.fields.map((field) => (
					<div key={field.label} className={`imf-ax-field imf-ax-field-${field.kind || "data"}`}>
						<dt>{field.label}</dt>
						<dd>{value_of(field)}</dd>
					</div>
				))}
			</dl>
		</section>
	);
}

// the table's columns: the name with what is under it (code, group, account...), the quantity with its unit, the
// amounts; the same as cards on a phone
function shape(lines) {
	const at = (kind) => lines.columns.map((c, i) => (c.kind === kind ? i : -1)).filter((i) => i >= 0);
	const title = at("title")[0];
	const subs = at("sub");
	const qty = at("qty")[0];
	const unit = at("unit")[0];
	const flag = at("flag")[0];
	const amounts = lines.columns.map((c, i) => (["money", "discount"].includes(c.kind) ? i : -1)).filter((i) => i >= 0);
	return { title, subs, qty, unit, flag, amounts };
}

function Lines({ lines, taxes, totals }) {
	const { title, subs, qty, unit, flag, amounts } = shape(lines);
	const last = amounts[amounts.length - 1];
	const cols = lines.columns;
	return (
		<section className="imf-ax-panel">
			<h2>Item ({lines.rows.length})</h2>
			<table className="imf-ax-grid">
				<thead>
					<tr>
						<th className="imf-ax-grid-no">No</th>
						<th>{cols[title].label}</th>
						{qty !== undefined && <th className="imf-ax-r">Qty</th>}
						{flag !== undefined && <th>{cols[flag].label}</th>}
						{amounts.map((i) => (
							<th key={i} className="imf-ax-r">{cols[i].label}</th>
						))}
					</tr>
				</thead>
				<tbody>
					{lines.rows.map((row, n) => (
						<tr key={n}>
							<td className="imf-ax-grid-no">{n + 1}</td>
							<td className="imf-ax-grid-title">
								<b>{row[title]}</b>
								<span>{subs.map((i) => row[i]).filter(Boolean).join(" · ")}</span>
								{/* (a phone: quantity × price under the name) */}
								{qty !== undefined && (
									<span className="imf-ax-grid-phone">
										{quantity.format(row[qty])} {unit !== undefined ? row[unit] : ""}
										{amounts.length > 1 ? ` × ${rupiah(row[amounts[0]])}` : ""}
									</span>
								)}
							</td>
							{qty !== undefined && (
								<td className="imf-ax-r imf-ax-grid-desk">
									{quantity.format(row[qty])} {unit !== undefined ? row[unit] : ""}
								</td>
							)}
							{flag !== undefined && <td className="imf-ax-grid-desk">{row[flag] ? "Ya" : "—"}</td>}
							{amounts.map((i) => (
								<td key={i} className={`imf-ax-r ${i === last ? "imf-ax-grid-amount" : "imf-ax-grid-desk"}`}>
									{cols[i].kind === "discount" && !row[i] ? "—" : rupiah(row[i])}
								</td>
							))}
						</tr>
					))}
				</tbody>
			</table>

			{taxes?.length > 0 && (
				<div className="imf-ax-taxes">
					<h3>Pajak</h3>
					{taxes.map((tax, i) => (
						<div key={i} className="imf-ax-sum-row">
							<span>
								{tax.label}
								{tax.rate ? ` (${percent.format(tax.rate)}%)` : ""}
							</span>
							<span>{rupiah(tax.amount)}</span>
						</div>
					))}
				</div>
			)}

			<div className="imf-ax-totals">
				{totals.map((t) => (
					<div key={t.label} className={`imf-ax-sum-row ${t.kind === "grand" ? "imf-ax-grand" : ""}`}>
						<span>{t.label}</span>
						<span>{t.kind === "minus" ? `− ${rupiah(t.value)}` : rupiah(t.value)}</span>
					</div>
				))}
			</div>
		</section>
	);
}

function Schedule({ rows }) {
	return (
		<section className="imf-ax-panel">
			<h2>Jadwal Pembayaran</h2>
			<table className="imf-ax-grid imf-ax-grid-plain">
				<thead>
					<tr>
						<th>Jatuh Tempo</th>
						<th className="imf-ax-r">Porsi</th>
						<th className="imf-ax-r">Jumlah</th>
					</tr>
				</thead>
				<tbody>
					{rows.map((row, i) => (
						<tr key={i}>
							<td>{row.due}</td>
							<td className="imf-ax-r">{percent.format(row.portion)}%</td>
							<td className="imf-ax-r">{rupiah(row.amount)}</td>
						</tr>
					))}
				</tbody>
			</table>
		</section>
	);
}
