// Approval inbox: a document's attachments, seen without leaving it: images as thumbnails, PDFs as tiles; one
// opened in a viewer over the page (the PDF itself, the image whole), previous / next, download, Esc closes.
import React, { useEffect, useRef, useState } from "react";
import { Icon } from "./ui.jsx";

// pdf.js (its legacy build, for older phones), loaded the first time a PDF is opened: every page drawn, on every
// browser (a phone's browser shows no PDF in a page by itself)
const PDFJS = "/assets/imogi_finance/js/lib/pdfjs-4.10.38.min.js";
let pdfjs = null;
function load_pdfjs() {
	pdfjs ||= import(/* the file as it is served, not bundled */ `${PDFJS}`).then((lib) => {
		lib.GlobalWorkerOptions.workerSrc = PDFJS.replace(".min.js", ".worker.min.js");
		return lib;
	});
	return pdfjs;
}

function PdfPages({ url }) {
	const box = useRef(null);
	const [state, setState] = useState("loading");
	useEffect(() => {
		let live = true;
		let task = null;
		const holder = box.current;
		holder.replaceChildren();
		setState("loading");
		load_pdfjs()
			.then((lib) => {
				task = lib.getDocument({ url, withCredentials: true });
				return task.promise;
			})
			.then(async (pdf) => {
				const width = Math.min(holder.clientWidth || 800, 1000);
				for (let n = 1; n <= pdf.numPages && live; n++) {
					const page = await pdf.getPage(n);
					const base = page.getViewport({ scale: 1 });
					const ratio = window.devicePixelRatio || 1;
					const view = page.getViewport({ scale: (width / base.width) * ratio });
					const canvas = document.createElement("canvas");
					canvas.width = view.width;
					canvas.height = view.height;
					canvas.style.width = `${view.width / ratio}px`;
					await page.render({ canvasContext: canvas.getContext("2d"), viewport: view }).promise;
					if (live) holder.appendChild(canvas);
				}
				if (live) setState("done");
			})
			.catch(() => live && setState("failed"));
		return () => {
			live = false;
			task?.destroy();
		};
	}, [url]);
	return (
		<div className="imf-ax-pdf">
			{state === "loading" && <div className="imf-ax-pdf-note">Memuat PDF…</div>}
			{state === "failed" && (
				<div className="imf-ax-pdf-note">
					PDF tidak bisa ditampilkan di sini. <a href={url} target="_blank" rel="noopener">Buka di tab baru</a>
				</div>
			)}
			<div ref={box} className="imf-ax-pdf-pages" />
		</div>
	);
}

const kind_of = (file) => {
	const ext = (file.file_name || file.file_url || "").split(".").pop().toLowerCase();
	if (["png", "jpg", "jpeg", "gif", "webp", "bmp"].includes(ext)) return "image";
	if (ext === "pdf") return "pdf";
	return "other";
};

export default function Attachments({ files }) {
	const [open, setOpen] = useState(null);
	if (!files?.length) return null;
	return (
		<section className="imf-ax-panel">
			<h2>Lampiran ({files.length})</h2>
			<div className="imf-ax-thumbs">
				{files.map((file, i) => {
					const kind = kind_of(file);
					return (
						<button key={file.file_url} className="imf-ax-thumb" onClick={() => (kind === "other" ? window.open(file.file_url) : setOpen(i))}
							title={file.file_name}>
							<span className={`imf-ax-thumb-face imf-ax-thumb-${kind}`}>
								{kind === "image" ? <img src={file.file_url} alt="" loading="lazy" /> : <Icon name="file" size={34} />}
								{kind === "pdf" && <em>PDF</em>}
							</span>
							<span className="imf-ax-thumb-name">{file.file_name}</span>
						</button>
					);
				})}
			</div>
			{open !== null && <Viewer files={files} at={open} setAt={setOpen} />}
		</section>
	);
}

function Viewer({ files, at, setAt }) {
	const file = files[at];
	const kind = kind_of(file);
	const many = files.length > 1;
	const go = (step) => setAt((at + step + files.length) % files.length);

	useEffect(() => {
		const keys = (e) => {
			if (e.key === "Escape") setAt(null);
			if (many && e.key === "ArrowRight") go(1);
			if (many && e.key === "ArrowLeft") go(-1);
		};
		document.addEventListener("keydown", keys);
		document.body.style.overflow = "hidden";
		return () => {
			document.removeEventListener("keydown", keys);
			document.body.style.overflow = "";
		};
	});

	return (
		<div className="imf-ax-viewer" role="dialog" aria-modal="true" aria-label={file.file_name} onClick={() => setAt(null)}>
			<div className="imf-ax-viewer-bar" onClick={(e) => e.stopPropagation()}>
				<span className="imf-ax-viewer-name">
					{file.file_name}
					{many && <small> · {at + 1}/{files.length}</small>}
				</span>
				{many && (
					<>
						<button className="imf-ax-viewer-btn" onClick={() => go(-1)} aria-label="Sebelumnya">‹</button>
						<button className="imf-ax-viewer-btn" onClick={() => go(1)} aria-label="Berikutnya">›</button>
					</>
				)}
				<a className="imf-ax-viewer-btn" href={file.file_url} download={file.file_name} aria-label="Unduh">
					<Icon name="download" />
				</a>
				<button className="imf-ax-viewer-btn" onClick={() => setAt(null)} aria-label="Tutup">
					<Icon name="x" />
				</button>
			</div>
			<div className="imf-ax-viewer-body" onClick={(e) => e.stopPropagation()}>
				{kind === "image" ? (
					<img src={file.file_url} alt={file.file_name} />
				) : (
					<PdfPages url={file.file_url} />
				)}
			</div>
		</div>
	);
}
