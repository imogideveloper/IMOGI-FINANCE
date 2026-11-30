// Panduan Imogi Finance: how to use the app, topic by topic (Indonesian, as its users work), from the Imogi
// Finance home and sidebar. A topic opens by its route too: /app/imogi-finance-guide/<topic>.
frappe.pages["imogi-finance-guide"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Panduan Imogi Finance"), single_column: true });
	// the sidebar's sections as tabs, each its topics in the menu beside the content (the sidebar's order)
	const $tabs = $(`<div class="imf-guide-tabs"></div>`).appendTo(page.main);
	const $body = $(`<div class="imf-guide">
			<nav class="imf-guide-nav"></nav>
			<article class="imf-guide-content"></article>
		</div>`).appendTo(page.main);
	add_styles();

	const keys = Object.keys(TOPICS);
	const sections = [...new Set(keys.map((key) => TOPICS[key].section))];
	for (const section of sections) {
		$(`<a href="#" class="imf-guide-tab" data-section="${section}">${section}</a>`)
			.appendTo($tabs)
			.on("click", (e) => {
				e.preventDefault();
				frappe.set_route("imogi-finance-guide", keys.find((key) => TOPICS[key].section === section));
			});
	}

	const $nav = $body.find(".imf-guide-nav");
	const show_menu = (section) => {
		if ($nav.attr("data-section") === section) return;
		$nav.attr("data-section", section).empty();
		for (const key of keys.filter((key) => TOPICS[key].section === section)) {
			$(`<a href="#" class="imf-guide-link" data-topic="${key}">${TOPICS[key].title}</a>`)
				.appendTo($nav)
				.on("click", (e) => {
					e.preventDefault();
					frappe.set_route("imogi-finance-guide", key);
				});
		}
	};

	const show = () => {
		const key = TOPICS[frappe.get_route()[1]] ? frappe.get_route()[1] : keys[0];
		const topic = TOPICS[key];
		$tabs.find(".imf-guide-tab").removeClass("active").filter(`[data-section="${topic.section}"]`).addClass("active");
		show_menu(topic.section);
		$nav.find(".imf-guide-link").removeClass("active").filter(`[data-topic="${key}"]`).addClass("active");
		const $content = $body.find(".imf-guide-content").html(`<h2>${topic.title}</h2>${topic.html}`);
		// "open" buttons: a new document / a settings form / a report / a list
		$content.find("[data-open]").on("click", (e) => {
			e.preventDefault();
			const [kind, doctype] = $(e.currentTarget).attr("data-open").split(":");
			if (kind === "new") frappe.new_doc(doctype);
			else if (kind === "form") frappe.set_route("Form", doctype);
			else if (kind === "report") frappe.set_route("query-report", doctype);
			else frappe.set_route("List", doctype);
		});
		$content.find('a[href^="#imf-"]').on("click", (e) => {
			e.preventDefault();
			$content.find($(e.currentTarget).attr("href"))[0]?.scrollIntoView({ behavior: "smooth", block: "start" });
		});
		$content.find("[data-topic-link]").on("click", (e) => {
			e.preventDefault();
			frappe.set_route("imogi-finance-guide", $(e.currentTarget).attr("data-topic-link"));
		});
		window.scrollTo(0, 0);
	};
	$(wrapper).on("show", show);
	show();
};

const open = (doctype, label) => `<a href="#" class="btn btn-xs btn-default" data-open="new:${doctype}">${label}</a>`;
const list = (doctype, label) => `<a href="#" class="btn btn-xs btn-default" data-open="list:${doctype}">${label}</a>`;
const topic_link = (key, label) => `<a href="#" data-topic-link="${key}">${label}</a>`;

const TOPICS = {
	"expense-request": {
		section: "Expense & Approval",
		title: "Expense Request",
		html: `
		<p class="imf-lead">Minta pembayaran biaya ke supplier: ajukan, disetujui, lalu Finance membayar.</p>
		<p>${open("Expense Request", "+ Buat Expense Request")} ${list("Expense Request", "Lihat daftar")}</p>

		<div class="imf-fx-flow">
			<div class="imf-fx-card"><span class="imf-fx-num">1</span><b>Ajukan</b><span class="imf-fx-who">Pemohon</span>
				<p>Isi lalu <i>Submit</i>.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">2</span><b>Disetujui</b><span class="imf-fx-who">Approver</span>
				<p>Approve per level.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">3</span><b>Invoice</b><span class="imf-fx-who">Finance</span>
				<p>Buat Purchase Invoice.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">4</span><b>Dibayar</b><span class="imf-fx-who">Finance</span>
				<p>Payment Entry.</p></div>
		</div>
		<div class="imf-steps">
			<span class="imf-step gray">Draft</span><span class="imf-arrow">→</span>
			<span class="imf-step orange">Pending Approval</span><span class="imf-arrow">→</span>
			<span class="imf-step blue">Approved</span><span class="imf-arrow">→</span>
			<span class="imf-step purple">Invoiced</span><span class="imf-arrow">→</span>
			<span class="imf-step green">Paid</span>
			<span class="imf-fx-or">atau</span><span class="imf-step red">Rejected</span>
		</div>

		<h3>Tab di form</h3>
		<div class="imf-fx-tabstrip">
			<a href="#imf-er-details">Details</a>
			<a href="#imf-er-deferred">Deferred <span class="imf-fx-opt">bila ada</span></a>
			<a href="#imf-er-tax">Tax Invoice <span class="imf-fx-opt">bila ada PPN</span></a>
			<a href="#imf-er-budget">Budget</a>
			<a href="#imf-er-approval">Approval</a>
			<a href="#imf-er-connections">Connections</a>
		</div>

		<h3 id="imf-er-details">1. Details</h3>
		<figure><img src="/assets/imogi_finance/guide/er-form.png?v=4" alt=""></figure>
		<ul class="imf-fx-list">
			<li><b>Supplier</b>: NPWP terisi sendiri.</li>
			<li><b>Items</b>: akun, divisi (Cost Center), jumlah <b>sebelum pajak</b>.</li>
			<li><b>PPN / PPh</b>: pilih bila ada, total dihitung sendiri.</li>
		</ul>

		<h3 id="imf-er-deferred">2. Deferred</h3>
		<figure><img src="/assets/imogi_finance/guide/er-deferred.png?v=1" alt=""><figcaption>Biaya dibayar di muka (mis. sewa setahun):
		centang <b>Deferred</b>, isi Start Date dan Months.</figcaption></figure>
		<figure><img src="/assets/imogi_finance/guide/er-deferred-tab.png?v=1" alt=""><figcaption>Jadwal pembebanan per bulan.</figcaption></figure>

		<h3 id="imf-er-tax">3. Tax Invoice</h3>
		<figure><img src="/assets/imogi_finance/guide/er-tax.png?v=1" alt=""><figcaption>Upload faktur pajak, <b>Read with OCR</b>, lalu
		dicek cocok tidaknya. Boleh diisi nanti di Purchase Invoice.</figcaption></figure>

		<h3 id="imf-er-budget">4. Budget</h3>
		<figure><img src="/assets/imogi_finance/guide/er-budget.png?v=1" alt=""><figcaption>Sisa anggaran akun + divisi itu. Kolom
		<i>Available</i> = sisa setelah ER ini.</figcaption></figure>
		<table class="imf-table imf-fx-compact imf-fx-status">
			<tr><th><span class="imf-step green">Within budget</span></th><td>Aman.</td></tr>
			<tr><th><span class="imf-step orange">Over budget: submit will warn</span></th><td>Boleh Submit, hanya peringatan.</td></tr>
			<tr><th><span class="imf-step red">Over budget: submit is refused</span></th><td>Submit ditolak.</td></tr>
		</table>

		<h3 id="imf-er-approval">5. Approval</h3>
		<div class="imf-fx-levels">
			<div><span class="imf-fx-amt">&lt; Rp 5 jt</span><b>1 orang</b><span>Atasan divisi</span></div>
			<div><span class="imf-fx-amt">Rp 5–50 jt</span><b>2 orang</b><span>+ Rina Wulandari</span></div>
			<div><span class="imf-fx-amt">≥ Rp 50 jt</span><b>3 orang</b><span>+ Hendra Gunawan</span></div>
		</div>
		<table class="imf-table imf-fx-compact">
			<tr><th>Bintaro Marketing</th><td>Ryan Yusda Raffi <span class="imf-fx-hint">Rina mulai Rp 10 jt · BBM cukup 1 orang</span></td></tr>
			<tr><th>Bintaro Service</th><td>Sugianto</td></tr>
			<tr><th>Cabang Bintaro (lainnya)</th><td>Dita Aulia</td></tr>
			<tr><th>Cabang Kalimalang</th><td>Brian Yosep Poltak <span class="imf-fx-hint">Parkir cukup 1 orang</span></td></tr>
			<tr><th>Kantor pusat &amp; cabang lain</th><td>Bayu Santoso <span class="imf-fx-hint">Parkir cukup 1 orang</span></td></tr>
		</table>
		<figure><img src="/assets/imogi_finance/guide/er-approve.png?v=3" alt=""><figcaption>Tombol <b>Approve</b> / <b>Reject</b> muncul untuk
		approver yang ditunggu. Daftar tugas: <a href="#" data-open="report:Outstanding Approvals">Outstanding Approvals</a>.</figcaption></figure>
		<figure><img src="/assets/imogi_finance/guide/er-approval.png?v=4" alt=""><figcaption>Siapa sudah approve, siapa ditunggu.</figcaption></figure>

		<h3 id="imf-er-connections">6. Connections</h3>
		<figure><img src="/assets/imogi_finance/guide/er-connections.png?v=1" alt=""><figcaption>Purchase Invoice dan pembayaran dari ER ini.
		Lanjutannya: ${topic_link("purchase-invoice", "Purchase Invoice")}.</figcaption></figure>

		<h3>Cetak</h3>
		<figure><img src="/assets/imogi_finance/guide/er-print.png?v=2" alt=""><figcaption>Nama approver tercetak sejak Submit, dengan tanggal
		<i>Disetujui</i>, atau <i>Belum disetujui</i> bila belum approve.</figcaption></figure>

		<h3>Tanya jawab</h3>
		<details class="imf-fx-faq"><summary>Ditolak?</summary><p>Baca alasannya di tab Approval → <i>Cancel</i> → <i>Amend</i> → Submit lagi.</p></details>
		<details class="imf-fx-faq"><summary>Salah isi setelah Submit?</summary><p>Selama belum ada invoice: <i>Cancel</i> → <i>Amend</i> → Submit lagi.</p></details>
		<details class="imf-fx-faq"><summary>Submit ditolak karena anggaran?</summary><p>Minta tambahan lewat <i>Additional Budget Request</i>.</p></details>
		<details class="imf-fx-faq"><summary>Reserved di tab Budget 0, di dashboard ada isinya?</summary><p>Normal: ER ini ada di kolom <i>This Document</i>.</p></details>
		<details class="imf-fx-faq"><summary>Divisi tanpa Approval Setting?</summary><p>Approval opsional: dokumen divisi yang belum punya approver langsung Approved saat disubmit. Kalau perlu approval, minta Accounts Manager menyiapkan setting-nya.</p></details>
		<details class="imf-fx-faq"><summary>“… is a group”</summary><p>Pilih divisi (mis. <i>Bintaro Marketing</i>), bukan cabang.</p></details>
		<details class="imf-fx-faq"><summary>“… have different approvers”</summary><p>Pisahkan jadi dua ER.</p></details>`,
	},

	"purchase-invoice": {
		section: "Expense & Approval",
		title: "Purchase Invoice",
		html: `
		<p class="imf-lead">Mencatat tagihan supplier sebagai hutang. Dibuat dari Expense Request atau Purchase Order.</p>
		<p>${list("Purchase Invoice", "Lihat daftar")}</p>

		<div class="imf-fx-flow">
			<div class="imf-fx-card"><span class="imf-fx-num">1</span><b>Buat</b><span class="imf-fx-who">Finance</span>
				<p>Dari ER / PO: <i>Create → Purchase Invoice</i>.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">2</span><b>Faktur pajak</b><span class="imf-fx-who">Finance</span>
				<p>Bila ada PPN.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">3</span><b>Submit</b><span class="imf-fx-who">Finance</span>
				<p>Hutang tercatat.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">4</span><b>Bayar</b><span class="imf-fx-who">Finance</span>
				<p><i>Create → Payment</i>.</p></div>
		</div>
		<div class="imf-steps">
			<span class="imf-step gray">Draft</span><span class="imf-arrow">→</span>
			<span class="imf-step orange">Unpaid</span><span class="imf-arrow">→</span>
			<span class="imf-step red">Overdue</span><span class="imf-fx-or">lewat jatuh tempo</span>
			<span class="imf-step orange">Partly Paid</span><span class="imf-arrow">→</span>
			<span class="imf-step green">Paid</span>
		</div>

		<h3>Cara membuat</h3>
		<table class="imf-table imf-fx-compact">
			<tr><th>Dari Expense Request</th><td>ER Approved → <b>Create → Purchase Invoice</b>.</td></tr>
			<tr><th>Dari Purchase Order</th><td>PO disetujui → <b>Create → Purchase Invoice</b>, atau PI baru → <b>Get Items From</b>. Boleh sebagian.</td></tr>
			<tr><th>Langsung</th><td><b>+ Add Purchase Invoice</b>.</td></tr>
		</table>
		<figure><img src="/assets/imogi_finance/guide/pi-get-items.png?v=1" width="580" alt=""></figure>

		<h3>Tab di form</h3>
		<div class="imf-fx-tabstrip">
			<a href="#imf-pi-details">Details</a>
			<a href="#imf-pi-deferred">Deferred</a>
			<a href="#imf-pi-tax">Tax Invoice</a>
			<a href="#imf-pi-payments">Payments</a>
			<a href="#imf-pi-address">Address &amp; Contact</a>
			<a href="#imf-pi-terms">Terms</a>
			<a href="#imf-pi-more">More Info</a>
			<a href="#imf-pi-connections">Connections</a>
		</div>

		<h3 id="imf-pi-details">1. Details</h3>
		<figure><img src="/assets/imogi_finance/guide/pi-details.png?v=1" alt=""><figcaption>Isi dari ER / PO terbawa. Lengkapi
		<b>Supplier Invoice No / Date</b>. <i>Outstanding</i> = sisa yang belum dibayar.</figcaption></figure>

		<h3 id="imf-pi-deferred">2. Deferred <span class="imf-fx-opt">bila ada</span></h3>
		<figure><img src="/assets/imogi_finance/guide/pi-deferred.png?v=1" alt=""><figcaption>Jadwal pembebanan per bulan, otomatis.</figcaption></figure>

		<h3 id="imf-pi-tax">3. Tax Invoice</h3>
		<figure><img src="/assets/imogi_finance/guide/pi-3-choose.png" alt=""><figcaption>Pilih <b>Tax Invoice No</b>: hanya faktur yang
		sudah diupload dan NPWP-nya sama.</figcaption></figure>
		<figure><img src="/assets/imogi_finance/guide/pi-tax.png?v=1" alt=""><figcaption>Cek cocok tidaknya dengan faktur. PI ber-PPN
		<b>wajib</b> punya faktur sebelum Submit.</figcaption></figure>

		<h3 id="imf-pi-payments">4. Payments</h3>
		<figure><img src="/assets/imogi_finance/guide/pi-payments.png?v=1" alt=""><figcaption><b>Get Advances Paid</b>: potong uang muka
		yang sudah dibayar ke supplier ini.</figcaption></figure>

		<h3 id="imf-pi-address">5. Address &amp; Contact</h3>
		<figure><img src="/assets/imogi_finance/guide/pi-address.png?v=1" alt=""><figcaption>Alamat supplier dan perusahaan, terisi sendiri.</figcaption></figure>

		<h3 id="imf-pi-terms">6. Terms</h3>
		<figure><img src="/assets/imogi_finance/guide/pi-terms.png?v=1" alt=""><figcaption>Jadwal jatuh tempo. Lewat tanggal itu: <i>Overdue</i>.</figcaption></figure>

		<h3 id="imf-pi-more">7. More Info</h3>
		<figure><img src="/assets/imogi_finance/guide/pi-more.png?v=1" alt=""><figcaption>Akun hutang supplier, terisi sendiri.</figcaption></figure>

		<h3 id="imf-pi-connections">8. Connections</h3>
		<figure><img src="/assets/imogi_finance/guide/pi-connections.png?v=2" alt=""><figcaption>Asalnya (ER / PO) dan pembayarannya.</figcaption></figure>

		<h3>Membayar</h3>
		<figure><img src="/assets/imogi_finance/guide/pi-create.png?v=1" width="580" alt=""><figcaption><b>Create → Payment</b>. Lihat
		${topic_link("payment-entry", "Payment Entry")}.</figcaption></figure>

		<h3>Cetak</h3>
		<figure><img src="/assets/imogi_finance/guide/pi-print.png?v=1" alt=""></figure>

		<h3>Tanya jawab</h3>
		<details class="imf-fx-faq"><summary>Faktur tidak muncul di pilihan?</summary><p>Cek di Tax Invoice OCR Upload: sudah diupload, NPWP sama, belum dipakai.</p></details>
		<details class="imf-fx-faq"><summary>Faktur pajak datang belakangan?</summary><p>Simpan Draft dulu, Submit setelah faktur dipilih.</p></details>
		<details class="imf-fx-faq"><summary>PO tidak ada menu Create → Purchase Invoice?</summary><p>PO belum disetujui, atau sudah ditagih penuh.</p></details>
		<details class="imf-fx-faq"><summary>Paid tapi tidak ada Payment Entry?</summary><p>Dibayar langsung di invoice-nya sendiri.</p></details>`,
	},

	"payment-entry": {
		section: "Expense & Approval",
		title: "Payment Entry",
		html: `
		<p class="imf-lead">Mencatat uang yang benar-benar keluar atau masuk rekening bank / kas.</p>
		<p>${list("Payment Entry", "Lihat daftar")} <a href="#" class="btn btn-xs btn-default" data-open="report:Open Advances">Open Advances</a></p>

		<div class="imf-fx-tabs">
			<div><span class="imf-step orange">Pay</span><span>Bayar supplier / karyawan.</span></div>
			<div><span class="imf-step green">Receive</span><span>Terima dari customer.</span></div>
			<div><span class="imf-step blue">Internal Transfer</span><span>Antar rekening sendiri.</span></div>
		</div>

		<h3>Cara membuat</h3>
		<table class="imf-table imf-fx-compact">
			<tr><th>Purchase / Sales Invoice</th><td><b>Create → Payment</b>.</td></tr>
			<tr><th>Customer Receipt</th><td><b>Create Payment Entry</b>. Wajib bila customer punya kuitansi terbuka.</td></tr>
			<tr><th>Transfer Application</th><td><b>Create Payment Entries</b>: satu per penerima.</td></tr>
			<tr><th>Expense Claim / Employee Advance</th><td><b>Create → Payment</b>.</td></tr>
			<tr><th>Langsung</th><td><b>+ Add Payment Entry</b>: uang muka atau Internal Transfer.</td></tr>
		</table>
		<figure><img src="/assets/imogi_finance/guide/pe-receipt-dialog.png?v=2" width="575" alt=""><figcaption>Dari Customer Receipt.</figcaption></figure>

		<h3>Bagian atas form</h3>
		<figure><img src="/assets/imogi_finance/guide/pe-receive.png?v=1" alt=""></figure>
		<ul class="imf-fx-list">
			<li><b>Mode of Payment</b> wajib; rekening bank / kas mengikutinya.</li>
			<li><b>Cheque</b>: nomor dan tanggal cek wajib diisi. Cara lain: terisi sendiri.</li>
			<li><b>Clearance Date</b>: terisi setelah dicocokkan dengan rekening koran.</li>
		</ul>

		<h3>Tab di form</h3>
		<div class="imf-fx-tabstrip">
			<a href="#imf-pe-invoices">Invoices</a>
			<a href="#imf-pe-other">Other Info</a>
			<a href="#imf-pe-connections">Connections</a>
		</div>

		<h3 id="imf-pe-invoices">1. Invoices</h3>
		<figure><img src="/assets/imogi_finance/guide/pe-pay.png?v=1" alt=""><figcaption>Invoice yang dibayar. <i>Remaining</i> lebih dari 0 =
		baru sebagian. Tanpa invoice = uang muka.</figcaption></figure>

		<h3 id="imf-pe-other">2. Other Info</h3>
		<figure><img src="/assets/imogi_finance/guide/pe-other.png?v=1" alt=""><figcaption>Rekening asal dan tujuan, terisi sendiri.</figcaption></figure>

		<h3 id="imf-pe-connections">3. Connections</h3>
		<figure><img src="/assets/imogi_finance/guide/pe-connections.png?v=1" alt=""><figcaption>Asalnya dan yang dibayar.</figcaption></figure>

		<h3>Setelah Submit</h3>
		<ul class="imf-fx-list">
			<li>Invoice, ER, Customer Receipt, dan Transfer Application ikut ter-update.</li>
			<li><b>Ledger</b>: lihat jurnalnya. <b>Actions → UnReconcile</b>: lepas dari invoice.</li>
			<li>Salah? <i>Cancel</i> → <i>Amend</i>.</li>
		</ul>

		<h3>Cetak</h3>
		<figure><img src="/assets/imogi_finance/guide/pe-print-pay.png?v=1" alt=""><figcaption><b>Pay</b>: Payment Voucher.</figcaption></figure>
		<figure><img src="/assets/imogi_finance/guide/pe-print-receive.png?v=1" alt=""><figcaption><b>Receive</b>: Bukti Penerimaan Uang.</figcaption></figure>

		<h3>Daftar</h3>
		<figure><img src="/assets/imogi_finance/guide/pe-list.png?v=1" alt=""></figure>

		<h3>Tanya jawab</h3>
		<details class="imf-fx-faq"><summary>“Customer Receipt Required”?</summary><p>Customer punya kuitansi terbuka: pilih kuitansinya, atau buat dari kuitansi.</p></details>
		<details class="imf-fx-faq"><summary>“Day Closed”?</summary><p>Tanggal itu sudah ditutup. Pakai tanggal lain.</p></details>
		<details class="imf-fx-faq"><summary>Rekening bank kosong?</summary><p>Pilih Mode of Payment dulu.</p></details>
		<details class="imf-fx-faq"><summary>Uang muka belum terpakai?</summary><p>Lihat laporan Open Advances.</p></details>`,
	},

	"payment-voucher": {
		section: "Expense & Approval",
		title: "Payment Voucher",
		html: `
		<p class="imf-lead">Uang keluar / masuk rekening <b>tanpa tagihan supplier</b>: admin bank, setor pajak, kas kecil, bunga bank.
		Ada tagihan supplier? Pakai ${topic_link("expense-request", "Expense Request")}.</p>
		<p>${open("Administrative Payment Voucher", "+ Buat Payment Voucher")} ${list("Administrative Payment Voucher", "Lihat daftar")}</p>

		<div class="imf-fx-flow">
			<div class="imf-fx-card"><span class="imf-fx-num">1</span><b>Ajukan</b><span class="imf-fx-who">Pemohon</span>
				<p>Isi lalu <i>Submit</i>.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">2</span><b>Disetujui</b><span class="imf-fx-who">Approver</span>
				<p>Hanya <i>Pay</i>.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">3</span><b>Post</b><span class="imf-fx-who">Finance</span>
				<p>Jurnal dibuat otomatis.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">4</span><b>Cocokkan bank</b><span class="imf-fx-who">Finance</span>
				<p>Di Bank Reconciliation.</p></div>
		</div>
		<div class="imf-steps">
			<span class="imf-step gray">Draft</span><span class="imf-arrow">→</span>
			<span class="imf-step orange">Pending Approval</span><span class="imf-arrow">→</span>
			<span class="imf-step blue">Approved</span><span class="imf-arrow">→</span>
			<span class="imf-step green">Posted</span>
			<span class="imf-fx-or">atau</span><span class="imf-step red">Rejected</span>
		</div>

		<h3>Tab di form</h3>
		<div class="imf-fx-tabstrip">
			<a href="#imf-pv-details">Details</a>
			<a href="#imf-pv-deferred">Deferred <span class="imf-fx-opt">bila ada</span></a>
			<a href="#imf-pv-budget">Budget</a>
			<a href="#imf-pv-approval">Approval</a>
			<a href="#imf-pv-connections">Connections</a>
		</div>

		<h3 id="imf-pv-details">1. Details</h3>
		<figure><img src="/assets/imogi_finance/guide/pv-details.png?v=1" alt=""></figure>
		<ul class="imf-fx-list">
			<li><b>Direction</b>: Pay (keluar) / Receive (masuk). <b>Bank/Cash Account</b>: rekening yang dipakai.</li>
			<li><b>Reason</b> + <b>Justification</b>: alasan dan keterangan. <b>Party</b> hanya perlu untuk akun hutang / piutang.</li>
			<li><b>Items</b>: akun lawan, divisi (Cost Center), jumlah.</li>
		</ul>
		<p class="imf-note">Wajib lampirkan bukti (ikon klip) untuk: Setoran Pajak, Denda, Refund, Sumbangan, Klaim Asuransi,
		Pengembalian Deposit, Lain-lain. Lihat ${topic_link("payment-voucher-reason", "Payment Voucher Reason")}.</p>

		<h3 id="imf-pv-deferred">2. Deferred</h3>
		<figure><img src="/assets/imogi_finance/guide/pv-deferred.png?v=1" alt=""><figcaption>Centang <b>Deferred</b> di baris (khusus Pay,
		mis. PBB, izin, asuransi): dibebankan per bulan otomatis.</figcaption></figure>

		<h3 id="imf-pv-budget">3. Budget</h3>
		<figure><img src="/assets/imogi_finance/guide/pv-budget.png?v=1" alt=""><figcaption>Sisa anggaran (khusus Pay), sama seperti di
		Expense Request.</figcaption></figure>

		<h3 id="imf-pv-approval">4. Approval</h3>
		<div class="imf-fx-levels">
			<div><span class="imf-fx-amt">&lt; Rp 50 jt</span><b>1 orang</b><span>Rina Wulandari</span></div>
			<div><span class="imf-fx-amt">≥ Rp 50 jt</span><b>2 orang</b><span>+ Hendra Gunawan</span></div>
			<div><span class="imf-fx-amt">Receive</span><b>Tanpa approval</b><span>Langsung Approved</span></div>
		</div>
		<figure><img src="/assets/imogi_finance/guide/pv-approve.png?v=1" alt=""><figcaption>Tombol <b>Approve</b> / <b>Reject</b> muncul
		untuk approver yang ditunggu.</figcaption></figure>
		<figure><img src="/assets/imogi_finance/guide/pv-approval.png?v=1" alt=""><figcaption>Siapa sudah approve, siapa ditunggu.</figcaption></figure>
		<figure><img src="/assets/imogi_finance/guide/pv-rejected.png?v=1" alt=""><figcaption>Ditolak: <i>Cancel → Amend</i> → Submit lagi.</figcaption></figure>

		<h3>Post (Finance)</h3>
		<figure><img src="/assets/imogi_finance/guide/pv-post.png?v=1" width="572" alt=""><figcaption>Voucher Approved → <b>Post</b> →
		cek tanggal → Post.</figcaption></figure>
		<figure><img src="/assets/imogi_finance/guide/pv-journal.png?v=1" alt=""><figcaption>Journal Entry dibuat otomatis, nomornya
		mengacu ke voucher.</figcaption></figure>

		<h3 id="imf-pv-connections">5. Connections</h3>
		<figure><img src="/assets/imogi_finance/guide/pv-connections.png?v=1" alt=""><figcaption>Jurnal voucher ini. Cancel voucher =
		jurnalnya ikut batal.</figcaption></figure>

		<h3>Cetak</h3>
		<figure><img src="/assets/imogi_finance/guide/pv-print.png?v=1" alt=""></figure>

		<h3>Daftar</h3>
		<figure><img src="/assets/imogi_finance/guide/pv-list.png?v=1" alt=""></figure>

		<h3>Tanya jawab</h3>
		<details class="imf-fx-faq"><summary>“Attachment Required”?</summary><p>Lampirkan bukti (ikon klip), lalu Submit lagi.</p></details>
		<details class="imf-fx-faq"><summary>“… needs a Party”?</summary><p>Isi Party Type dan Party.</p></details>
		<details class="imf-fx-faq"><summary>“Not Deferrable”?</summary><p>Akunnya belum boleh Deferred. Hilangkan centangnya.</p></details>
		<details class="imf-fx-faq"><summary>Tombol Post tidak muncul?</summary><p>Hanya saat Approved, untuk Finance yang diizinkan di ${topic_link("payment-voucher-settings", "Payment Voucher Settings")}.</p></details>
		<details class="imf-fx-faq"><summary>“Day Closed” saat Post?</summary><p>Tanggal itu sudah ditutup. Pakai tanggal lain.</p></details>
		<details class="imf-fx-faq"><summary>Salah posting?</summary><p><i>Cancel</i> → <i>Amend</i> → perbaiki → Submit.</p></details>`,
	},

	"open-advances": {
		section: "Expense & Approval",
		title: "Open Advances",
		html: `
		<p class="imf-lead">Uang muka yang sudah dibayar / diterima tapi belum dipotongkan ke invoice.</p>
		<p><a href="#" class="btn btn-xs btn-default" data-open="report:Open Advances">Buka laporan</a></p>

		<figure><img src="/assets/imogi_finance/guide/oa-report.png?v=1" alt=""><figcaption>Yang paling lama di atas.
		Klik nama atau nomor voucher untuk membuka.</figcaption></figure>
		<table class="imf-table imf-fx-compact imf-fx-status">
			<tr><th><span class="imf-step orange">Open</span></th><td>Belum dipakai sama sekali.</td></tr>
			<tr><th><span class="imf-step blue">Partly</span></th><td>Sebagian sudah dipotongkan.</td></tr>
			<tr><th><span class="imf-step red">63d</span></th><td>Umur. Merah = lebih dari 30 hari, segera dibereskan.</td></tr>
		</table>

		<h3>Memakai uang muka</h3>
		<table class="imf-table imf-fx-compact">
			<tr><th>Supplier</th><td>Di Purchase Invoice: tab <b>Payments → Get Advances Paid</b>.</td></tr>
			<tr><th>Customer</th><td>Di Sales Invoice: <b>Get Advances Received</b>.</td></tr>
			<tr><th>Karyawan</th><td>Di Expense Claim: tabel <b>Advances</b> terisi sendiri, isi <i>Allocated Amount</i>.</td></tr>
		</table>`,
	},

	"expense-claim": {
		section: "Expense & Approval",
		title: "Expense Claim",
		html: `
		<p class="imf-lead">Karyawan minta ganti uang yang sudah dipakai untuk kantor (dinas, transport, makan).</p>
		<p>${open("Expense Claim", "+ Buat Expense Claim")} ${list("Expense Claim", "Lihat daftar")}</p>

		<div class="imf-fx-flow">
			<div class="imf-fx-card"><span class="imf-fx-num">1</span><b>Ajukan</b><span class="imf-fx-who">Karyawan</span>
				<p>Isi biaya, lalu <i>Save</i>.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">2</span><b>Disetujui</b><span class="imf-fx-who">Approver</span>
				<p>Approval Status <i>Approved</i> → <i>Submit</i>.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">3</span><b>Dibayar</b><span class="imf-fx-who">Finance</span>
				<p><i>Create → Payment</i>.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">4</span><b>Selesai</b><span class="imf-fx-who">Finance</span>
				<p>Status <i>Paid</i>.</p></div>
		</div>
		<div class="imf-steps">
			<span class="imf-step gray">Draft</span><span class="imf-arrow">→</span>
			<span class="imf-step orange">Unpaid</span><span class="imf-arrow">→</span>
			<span class="imf-step green">Paid</span>
			<span class="imf-fx-or">atau</span><span class="imf-step red">Rejected</span>
		</div>

		<h3>Tab di form</h3>
		<div class="imf-fx-tabstrip">
			<a href="#imf-ec-expenses">Expenses &amp; Advances</a>
			<a href="#imf-ec-accounting">Accounting</a>
			<a href="#imf-ec-more">More Info</a>
			<a href="#imf-ec-dashboard">Dashboard</a>
		</div>

		<h3 id="imf-ec-expenses">1. Expenses &amp; Advances</h3>
		<figure><img src="/assets/imogi_finance/guide/ec-form.png?v=1" alt=""></figure>
		<ul class="imf-fx-list">
			<li><b>Expense Approver</b>: yang menyetujui. Tugasnya muncul di <a href="#" data-open="report:Outstanding Approvals">Outstanding Approvals</a>.</li>
			<li><b>Expenses</b>: tanggal, jenis, keterangan, jumlah. <i>Sanctioned</i> = yang disetujui.</li>
			<li><b>Advances</b>: kasbon karyawan terisi sendiri dan dipotongkan.</li>
		</ul>

		<h3 id="imf-ec-accounting">2. Accounting</h3>
		<figure><img src="/assets/imogi_finance/guide/ec-accounting.png?v=1" alt=""><figcaption>Tanggal pembukuan, akun hutang ke karyawan,
		dan divisi (Cost Center).</figcaption></figure>

		<h3 id="imf-ec-more">3. More Info</h3>
		<p>Status klaim.</p>

		<h3 id="imf-ec-dashboard">4. Dashboard</h3>
		<figure><img src="/assets/imogi_finance/guide/ec-dashboard.png?v=1" alt=""><figcaption>Pembayaran dan kasbon yang terkait.</figcaption></figure>

		<h3>Membayar</h3>
		<figure><img src="/assets/imogi_finance/guide/ec-create.png?v=1" width="580" alt=""><figcaption><b>Create → Payment</b>. Banyak klaim
		sekaligus: <a href="#" data-open="list:Transfer Application">Transfer Application</a>.</figcaption></figure>

		<h3>Tanya jawab</h3>
		<details class="imf-fx-faq"><summary>Tidak bisa Submit?</summary><p>Approval Status harus <i>Approved</i> / <i>Rejected</i> dulu. Yang Submit: Expense Approver atau HR.</p></details>
		<details class="imf-fx-faq"><summary>Ditolak?</summary><p>Approval Status <i>Rejected</i>. Buat klaim baru bila perlu.</p></details>`,
	},

	"approval-setting": {
		section: "Expense & Approval",
		title: "Approval Setting",
		html: `
		<p class="imf-lead">Mengatur siapa yang menyetujui dokumen. Diatur oleh Accounts Manager.</p>
		<p>${list("Approval Setting", "Buka Approval Setting")}</p>

		<figure><img src="/assets/imogi_finance/guide/as-list.png?v=1" alt=""><figcaption>Satu setting per tingkat: National, cabang,
		atau divisi. Dokumen memakai setting <b>terdekat</b> dari divisinya ke atas.</figcaption></figure>
		<div class="imf-fx-levels">
			<div><span class="imf-fx-amt">National</span><b>Semua divisi</b><span>Default perusahaan</span></div>
			<div><span class="imf-fx-amt">Branch</span><b>Satu cabang</b><span>Divisi di cabang itu</span></div>
			<div><span class="imf-fx-amt">Cost Center</span><b>Satu divisi</b><span>Paling spesifik</span></div>
		</div>

		<h3>Aturan</h3>
		<figure><img src="/assets/imogi_finance/guide/as-form.png?v=1" alt=""><figcaption>Satu baris per jenis dokumen: Expense Request,
		Payment Voucher, Purchase (RFQ/PO), Budget, Transfer Application.</figcaption></figure>
		<figure><img src="/assets/imogi_finance/guide/as-line.png?v=1" alt=""><figcaption>Klik baris: approver tiap level dan batas
		nominalnya. Level ikut menyetujui bila total dokumen masuk rentangnya.</figcaption></figure>
		<ul class="imf-fx-list">
			<li><b>All Other Accounts</b>: aturan untuk semua akun yang tidak punya baris sendiri (ER dan PV).</li>
			<li>Akun tertentu beda approver? Tambah baris dengan akun itu (mis. <i>Biaya Parkir</i> cukup 1 orang).</li>
		</ul>

		<h3>Cost Centers Covered</h3>
		<figure><img src="/assets/imogi_finance/guide/as-coverage.png?v=1" alt=""><figcaption>Divisi mana yang memakai setting ini
		(<i>This setting</i>), dan mana yang punya setting sendiri.</figcaption></figure>

		<h3>Tanya jawab</h3>
		<details class="imf-fx-faq"><summary>Dokumen langsung Approved tanpa approver?</summary><p>Divisi itu belum tercakup setting mana pun, jadi approval dilewati. Kalau mau diwajibkan, tambah baris jenis dokumennya di setting National.</p></details>
		<details class="imf-fx-faq"><summary>Ganti approver, dokumen lama ikut?</summary><p>Tidak. Hanya dokumen yang di-Submit setelahnya.</p></details>`,
	},

	"outstanding-approvals": {
		section: "Expense & Approval",
		title: "Outstanding Approvals",
		html: `
		<p class="imf-lead">Daftar dokumen yang sedang menunggu persetujuan: ER, Payment Voucher, pembelian, budget, Internal Charge,
		Transfer Application, dan Expense Claim.</p>
		<p><a href="#" class="btn btn-xs btn-default" data-open="report:Outstanding Approvals">Buka laporan</a></p>

		<figure><img src="/assets/imogi_finance/guide/oap-me.png?v=1" alt=""><figcaption>Approver melihat tugasnya sendiri. Klik nomor
		dokumen untuk membuka lalu Approve / Reject.</figcaption></figure>
		<table class="imf-table imf-fx-compact imf-fx-status">
			<tr><th><span class="imf-step green">5d</span></th><td>Menunggu sampai 7 hari.</td></tr>
			<tr><th><span class="imf-step orange">15d</span></th><td>8–30 hari.</td></tr>
			<tr><th><span class="imf-step red">48d</span></th><td>Lebih dari 30 hari: perlu ditindaklanjuti.</td></tr>
		</table>
		<p><b>Level</b> 2/2 = menunggu approver kedua dari dua. Internal Charge: <i>Line 1/3</i> = baris pertama dari tiga.</p>

		<h3>Untuk Accounts Manager</h3>
		<figure><img src="/assets/imogi_finance/guide/oap-all.png?v=1" alt=""><figcaption>Pilih <b>All Approvers</b> untuk melihat semua
		yang tertunda, atau satu approver tertentu.</figcaption></figure>`,
	},

	"expense-description": {
		section: "Expense & Approval",
		title: "Expense Description",
		html: `
		<p class="imf-lead">Pilihan keterangan baris biaya di Expense Request dan Payment Voucher. Diatur oleh Accounts Manager.</p>
		<p>${list("Expense Description", "Buka daftar")}</p>
		<figure><img src="/assets/imogi_finance/guide/ed-list.png?v=1" alt=""></figure>
		<ul class="imf-fx-list">
			<li><b>Description</b>: maksimal 24 huruf, supaya terbaca utuh di baris dokumen.</li>
			<li><b>Applies To</b>: muncul di Expense Request atau Payment Voucher.</li>
			<li><b>Disabled</b>: sembunyikan dari pilihan tanpa menghapus.</li>
		</ul>`,
	},

	"payment-voucher-reason": {
		section: "Expense & Approval",
		title: "Payment Voucher Reason",
		html: `
		<p class="imf-lead">Daftar alasan Payment Voucher. Diatur oleh Accounts Manager.</p>
		<p>${list("Payment Voucher Reason", "Buka daftar")}</p>
		<figure><img src="/assets/imogi_finance/guide/pv-reasons.png?v=1" alt=""></figure>
		<ul class="imf-fx-list">
			<li><b>For</b>: Pay, Receive, atau kosong (keduanya).</li>
			<li><b>Requires Attachment</b>: voucher wajib dilampiri bukti sebelum Submit.</li>
			<li><b>Disabled</b>: sembunyikan dari pilihan.</li>
		</ul>`,
	},

	"payment-voucher-settings": {
		section: "Expense & Approval",
		title: "Payment Voucher Settings",
		html: `
		<p class="imf-lead">Setting Payment Voucher. Diatur oleh Accounts Manager.</p>
		<p><a href="#" class="btn btn-xs btn-default" data-open="form:Payment Voucher Settings">Buka setting</a></p>
		<figure><img src="/assets/imogi_finance/guide/pv-settings.png?v=1" alt=""></figure>
		<ul class="imf-fx-list">
			<li><b>Posted By</b>: siapa yang boleh Post (tim Accounts, atau Accounts Manager saja).</li>
			<li><b>Default Mode of Payment</b>: terisi otomatis di voucher baru.</li>
			<li><b>Mode of Payment Required</b>: wajib diisi sebelum Save.</li>
		</ul>`,
	},

	"budget-control-dashboard": {
		section: "Budget Control",
		title: "Budget Control Dashboard",
		html: `
		<p class="imf-lead">Posisi anggaran tahun ini per divisi dan akun: berapa terpakai, dicadangkan, dan sisanya.</p>
		<p><a href="#" class="btn btn-xs btn-default" data-open="report:Budget Control Dashboard">Buka dashboard</a></p>

		<div class="imf-fx-tabs">
			<div><b>Position</b><span>Posisi sekarang. Tampilan awal.</span></div>
			<div><b>Movements</b><span>Pergerakan dalam satu periode.</span></div>
			<div><b>Budget Changes</b><span>Perubahan anggaran.</span></div>
		</div>
		<p>Pilih di filter <b>View</b>. Klik panah di nama divisi, atau <b>Expand All</b>, untuk melihat per akun.</p>

		<h3>Position</h3>
		<figure><img src="/assets/imogi_finance/guide/bcd-position.png?v=1" alt=""><figcaption><b>Available</b> = Allocated − Actual −
		Reserved. Merah di kartu atas = ada anggaran yang terlampaui.</figcaption></figure>
		<table class="imf-table imf-fx-compact">
			<tr><th>Actual (GL)</th><td>Sudah dibukukan (invoice, jurnal).</td></tr>
			<tr><th>Reserved</th><td>Dicadangkan: ER / Payment Voucher yang belum di-invoice / di-post, PO yang belum ditagih.</td></tr>
		</table>
		<table class="imf-table imf-fx-compact imf-fx-status">
			<tr><th><span class="imf-step gray">Unused</span></th><td>Belum terpakai.</td></tr>
			<tr><th><span class="imf-step green">In Use</span></th><td>Terpakai sampai 75%.</td></tr>
			<tr><th><span class="imf-step orange">Warning</span></th><td>Di atas 75%.</td></tr>
			<tr><th><span class="imf-step red">Critical</span></th><td>Di atas 90%.</td></tr>
			<tr><th><span class="imf-step red">Over Budget</span></th><td>Habis atau terlampaui.</td></tr>
		</table>

		<h3>Movements</h3>
		<figure><img src="/assets/imogi_finance/guide/bcd-movements.png?v=1" alt=""><figcaption>Isi <b>From Date</b> dan <b>To Date</b>
		untuk periodenya.</figcaption></figure>
		<table class="imf-table imf-fx-compact">
			<tr><th>Reservation (+)</th><td>ER, Payment Voucher, atau PO dibuat.</td></tr>
			<tr><th>Consumption (−)</th><td>Jadi invoice, atau voucher di-Post.</td></tr>
			<tr><th>Reversal (+)</th><td>Invoice-nya dibatalkan.</td></tr>
			<tr><th>Release (−)</th><td>Dokumen ditolak atau dibatalkan sebelum dibukukan.</td></tr>
		</table>

		<h3>Budget Changes</h3>
		<figure><img src="/assets/imogi_finance/guide/bcd-changes.png?v=1" alt=""></figure>
		<table class="imf-table imf-fx-compact">
			<tr><th>Allocated</th><td>Anggaran awal.</td></tr>
			<tr><th>Supplement</th><td>Tambahan dari Additional Budget Request.</td></tr>
			<tr><th>Reclass</th><td>Pindahan dari Budget Reclass Request.</td></tr>
			<tr><th>Budget YTD</th><td>Anggaran sampai bulan ini.</td></tr>
		</table>`,
	},

	"budget-plan": {
		section: "Budget Control",
		title: "Budget Plan",
		html: `
		<p class="imf-lead">Anggaran setahun satu divisi dalam satu form. Diatur oleh Accounts Manager.</p>
		<p>${open("Budget Plan", "+ Buat Budget Plan")} ${list("Budget Plan", "Lihat daftar")}</p>

		<div class="imf-fx-flow">
			<div class="imf-fx-card"><span class="imf-fx-num">1</span><b>Akun</b><span class="imf-fx-who">Finance</span>
				<p>Divisi, tahun, akun dan jumlahnya.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">2</span><b>Per bulan</b><span class="imf-fx-who">Finance</span>
				<p>Rata, atau persen per bulan.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">3</span><b>Kontrol</b><span class="imf-fx-who">Finance</span>
				<p>Stop / Warn bila terlampaui.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">4</span><b>Submit</b><span class="imf-fx-who">Finance</span>
				<p>Account Budget dibuat otomatis.</p></div>
		</div>

		<h3>Akun</h3>
		<figure><img src="/assets/imogi_finance/guide/bp-form.png?v=1" alt=""><figcaption>Satu baris per akun biaya. <b>Action</b> kosong =
		ikut Control Action di bawah. <b>Account Budget</b> = anggaran yang dibuat saat Submit.</figcaption></figure>

		<h3>Monthly Distribution</h3>
		<figure><img src="/assets/imogi_finance/guide/bp-distribution.png?v=1" alt=""><figcaption><b>Equal</b>: dibagi rata 12 bulan.
		Tabel dalam juta rupiah.</figcaption></figure>
		<figure><img src="/assets/imogi_finance/guide/bp-custom.png?v=1" alt=""><figcaption><b>Custom</b>: isi persen tiap bulan
		(mis. lebih besar di bulan ramai).</figcaption></figure>

		<h3>Control Action</h3>
		<figure><img src="/assets/imogi_finance/guide/bp-control.png?v=1" alt=""></figure>
		<table class="imf-table imf-fx-compact">
			<tr><th>Stop</th><td>Dokumen ditolak bila melebihi anggaran.</td></tr>
			<tr><th>Warn</th><td>Hanya peringatan.</td></tr>
			<tr><th>Ignore</th><td>Tidak dicek.</td></tr>
		</table>
		<p><b>Annual</b> = anggaran setahun, <b>Monthly</b> = sampai bulan berjalan. Expense Request dan Payment Voucher ikut baris
		<i>Actual Expenses</i>.</p>

		<h3>Tanya jawab</h3>
		<details class="imf-fx-faq"><summary>Ubah anggaran setelah Submit?</summary><p>Lewat Additional Budget Request (tambah) atau Budget Reclass Request (pindah).</p></details>
		<details class="imf-fx-faq"><summary>“Plan Exists”?</summary><p>Satu divisi hanya satu Budget Plan per tahun.</p></details>
		<details class="imf-fx-faq"><summary>“Use a Budget Plan” saat membuat Account Budget?</summary><p>Anggaran dibuat dari Budget Plan, tidak langsung.</p></details>
		<details class="imf-fx-faq"><summary>Cancel Budget Plan?</summary><p>Account Budget yang dibuatnya ikut batal.</p></details>`,
	},

	"account-budget": {
		section: "Budget Control",
		title: "Account Budget",
		html: `
		<p class="imf-lead">Anggaran satu akun di satu divisi. Dibuat otomatis dari ${topic_link("budget-plan", "Budget Plan")}: satu baris
		plan = satu Account Budget.</p>
		<p>${list("Budget", "Lihat daftar")}</p>

		<figure><img src="/assets/imogi_finance/guide/ab-list.png?v=1" alt=""><figcaption>Yang tampil: anggaran yang berlaku
		(Submitted). Anggaran baru dibuat lewat <b>Add Budget Plan</b>.</figcaption></figure>

		<h3>Isi</h3>
		<figure><img src="/assets/imogi_finance/guide/ab-form.png?v=1" alt=""></figure>
		<ul class="imf-fx-list">
			<li>Pita biru di atas: <b>From</b> Budget Plan asalnya, <b>Revision of</b> anggaran sebelumnya, <b>by</b> permintaan yang mengubahnya.</li>
			<li><b>Distribute Equally</b>: jumlah per bulan × 12 = anggaran setahun.</li>
			<li><b>Control Action</b> di bawah: sama seperti di Budget Plan, masih bisa diubah setelah Submit.</li>
		</ul>

		<h3>Berubah</h3>
		<p>Tidak diubah langsung. Lewat Additional Budget Request (tambah) atau Budget Reclass Request (pindah): setelah disetujui,
		anggaran lama menjadi <i>Cancelled</i> dan revisinya yang berlaku.</p>`,
	},

	"additional-budget-request": {
		section: "Budget Control",
		title: "Additional Budget Request",
		html: `
		<p class="imf-lead">Minta tambahan anggaran di tengah tahun untuk satu akun di satu divisi.</p>
		<p>${open("Additional Budget Request", "+ Buat permintaan")} ${list("Additional Budget Request", "Lihat daftar")}</p>

		<div class="imf-fx-flow">
			<div class="imf-fx-card"><span class="imf-fx-num">1</span><b>Ajukan</b><span class="imf-fx-who">Pemohon</span>
				<p>Divisi, akun, jumlah, alasan. <i>Submit</i>.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">2</span><b>Disetujui</b><span class="imf-fx-who">Approver</span>
				<p>Approve per level.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">3</span><b>Anggaran naik</b><span class="imf-fx-who">Otomatis</span>
				<p>Account Budget direvisi.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">4</span><b>Dipakai</b><span class="imf-fx-who">Pemohon</span>
				<p>ER / PV bisa di-Submit.</p></div>
		</div>
		<div class="imf-steps">
			<span class="imf-step gray">Draft</span><span class="imf-arrow">→</span>
			<span class="imf-step orange">Pending Approval</span><span class="imf-arrow">→</span>
			<span class="imf-step green">Approved</span>
			<span class="imf-fx-or">atau</span><span class="imf-step red">Rejected</span>
		</div>

		<h3>Tab di form</h3>
		<div class="imf-fx-tabstrip">
			<a href="#imf-abr-details">Details</a>
			<a href="#imf-abr-approval">Approval</a>
		</div>

		<h3 id="imf-abr-details">1. Details</h3>
		<figure><img src="/assets/imogi_finance/guide/abr-form.png?v=1" alt=""></figure>
		<ul class="imf-fx-list">
			<li><b>Reason</b>: pilih dari daftar ${topic_link("budget-request-reason", "Budget Request Reason")}. <b>Details</b>: keterangan tambahan, opsional.</li>
			<li><b>Budget</b> terisi sendiri: anggaran sekarang, terpakai (Actual + Reserved), sisa, dan anggaran setelah disetujui.</li>
			<li>Akun belum punya anggaran? Saat disetujui, anggaran baru dibuat.</li>
		</ul>

		<h3 id="imf-abr-approval">2. Approval</h3>
		<div class="imf-fx-levels">
			<div><span class="imf-fx-amt">&lt; Rp 50 jt</span><b>1 orang</b><span>Rina Wulandari</span></div>
			<div><span class="imf-fx-amt">≥ Rp 50 jt</span><b>2 orang</b><span>+ Hendra Gunawan</span></div>
			<div><span class="imf-fx-amt">Diatur di</span><b>Approval Setting</b><span>Baris <i>Budget</i></span></div>
		</div>
		<figure><img src="/assets/imogi_finance/guide/abr-approve.png?v=1" alt=""><figcaption>Tombol <b>Approve</b> / <b>Reject</b> untuk
		approver yang ditunggu.</figcaption></figure>
		<figure><img src="/assets/imogi_finance/guide/abr-approval.png?v=1" alt=""><figcaption>Siapa sudah approve, siapa ditunggu.</figcaption></figure>
		<figure><img src="/assets/imogi_finance/guide/abr-result.png?v=1" alt=""><figcaption>Setelah disetujui: <b>Revised Budget</b> =
		Account Budget yang baru.</figcaption></figure>

		<h3>Daftar</h3>
		<figure><img src="/assets/imogi_finance/guide/abr-list.png?v=1" alt=""></figure>

		<h3>Tanya jawab</h3>
		<details class="imf-fx-faq"><summary>Salah, sudah Approved?</summary><p><i>Cancel</i>: anggaran dikurangi kembali.</p></details>
		<details class="imf-fx-faq"><summary>Ditolak?</summary><p><i>Cancel</i> → <i>Amend</i> → perbaiki → Submit lagi.</p></details>
		<details class="imf-fx-faq"><summary>“Not in Use”?</summary><p>Fitur ini dimatikan di ${topic_link("budget-control-settings", "Budget Control Settings")}.</p></details>
		<details class="imf-fx-faq"><summary>“… must be an expense account”?</summary><p>Pilih akun biaya, bukan grup.</p></details>`,
	},

	"budget-reclass-request": {
		section: "Budget Control",
		title: "Budget Reclass Request",
		html: `
		<p class="imf-lead">Pindahkan anggaran dari satu akun / divisi ke yang lain. Total anggaran perusahaan tidak berubah.</p>
		<p>${open("Budget Reclass Request", "+ Buat permintaan")} ${list("Budget Reclass Request", "Lihat daftar")}</p>

		<div class="imf-fx-flow">
			<div class="imf-fx-card"><span class="imf-fx-num">1</span><b>Ajukan</b><span class="imf-fx-who">Pemohon</span>
				<p>Dari mana, ke mana, jumlah, alasan.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">2</span><b>Disetujui</b><span class="imf-fx-who">Approver</span>
				<p>Approve per level.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">3</span><b>Dipindah</b><span class="imf-fx-who">Otomatis</span>
				<p>From turun, To naik.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">4</span><b>Dipakai</b><span class="imf-fx-who">Pemohon</span>
				<p>ER / PV bisa di-Submit.</p></div>
		</div>
		<div class="imf-steps">
			<span class="imf-step gray">Draft</span><span class="imf-arrow">→</span>
			<span class="imf-step orange">Pending Approval</span><span class="imf-arrow">→</span>
			<span class="imf-step green">Approved</span>
			<span class="imf-fx-or">atau</span><span class="imf-step red">Rejected</span>
		</div>

		<h3>Tab di form</h3>
		<div class="imf-fx-tabstrip">
			<a href="#imf-brr-details">Details</a>
			<a href="#imf-brr-approval">Approval</a>
		</div>

		<h3 id="imf-brr-details">1. Details</h3>
		<figure><img src="/assets/imogi_finance/guide/brr-form.png?v=1" alt=""></figure>
		<ul class="imf-fx-list">
			<li><b>From</b>: divisi dan akun asal. Yang bisa dipindah hanya <b>Available</b> (belum terpakai / dicadangkan).</li>
			<li><b>To</b>: divisi dan akun tujuan. Belum punya anggaran? Dibuat saat disetujui.</li>
			<li><b>Reason</b> dari daftar ${topic_link("budget-request-reason", "Budget Request Reason")}, <b>Details</b> opsional.</li>
		</ul>

		<h3 id="imf-brr-approval">2. Approval</h3>
		<figure><img src="/assets/imogi_finance/guide/brr-approve.png?v=1" alt=""><figcaption>Tombol <b>Approve</b> / <b>Reject</b> untuk
		approver yang ditunggu.</figcaption></figure>
		<figure><img src="/assets/imogi_finance/guide/brr-approval.png?v=1" alt=""><figcaption><b>Approval Cost Center</b>: induk yang membawahi
		From dan To (mis. cabang). Approver-nya dari baris <i>Budget</i> di Approval Setting induk itu.</figcaption></figure>
		<p>Setelah disetujui, bagian <b>Result</b> menunjukkan Account Budget baru di sisi From dan To.</p>

		<h3>Daftar</h3>
		<figure><img src="/assets/imogi_finance/guide/brr-list.png?v=1" alt=""></figure>

		<h3>Tanya jawab</h3>
		<details class="imf-fx-faq"><summary>“Only … of the From budget is available”?</summary><p>Jumlah melebihi sisa anggaran asal. Kecilkan jumlahnya.</p></details>
		<details class="imf-fx-faq"><summary>“No Budget”?</summary><p>Divisi / akun asal belum punya anggaran.</p></details>
		<details class="imf-fx-faq"><summary>“From and To are the same budget”?</summary><p>Pilih divisi atau akun tujuan yang lain.</p></details>
		<details class="imf-fx-faq"><summary>Salah, sudah Approved?</summary><p><i>Cancel</i>: kedua anggaran dikembalikan.</p></details>
		<details class="imf-fx-faq"><summary>“Not in Use”?</summary><p>Fitur ini dimatikan di ${topic_link("budget-control-settings", "Budget Control Settings")}.</p></details>`,
	},

	"internal-charge": {
		section: "Budget Control",
		title: "Internal Charge",
		html: `
		<p class="imf-lead">Membagi biaya yang dibayar satu divisi ke divisi lain yang ikut memakai (sewa bersama, listrik, internet).
		Uangnya tidak berpindah, hanya bebannya.</p>
		<p>${open("Internal Charge", "+ Buat Internal Charge")} ${list("Internal Charge", "Lihat daftar")}</p>

		<div class="imf-fx-flow">
			<div class="imf-fx-card"><span class="imf-fx-num">1</span><b>Ajukan</b><span class="imf-fx-who">Pembayar</span>
				<p>Divisi pembayar, divisi yang dibebani.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">2</span><b>Disetujui</b><span class="imf-fx-who">Tiap divisi</span>
				<p>Approver divisi yang dibebani, bersamaan.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">3</span><b>Dibukukan</b><span class="imf-fx-who">Otomatis</span>
				<p>Jurnal dibuat saat semua setuju.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">4</span><b>Post</b><span class="imf-fx-who">Finance</span>
				<p>Hanya bila jurnal gagal dibuat otomatis.</p></div>
		</div>
		<div class="imf-steps">
			<span class="imf-step gray">Draft</span><span class="imf-arrow">→</span>
			<span class="imf-step orange">Pending Approval</span><span class="imf-arrow">→</span>
			<span class="imf-step green">Posted</span>
			<span class="imf-fx-or">atau</span><span class="imf-step red">Rejected</span>
		</div>

		<h3>Tab di form</h3>
		<div class="imf-fx-tabstrip">
			<a href="#imf-ich-details">Details</a>
			<a href="#imf-ich-approval">Approval</a>
		</div>

		<h3 id="imf-ich-details">1. Details</h3>
		<figure><img src="/assets/imogi_finance/guide/ich-form.png?v=1" alt=""><figcaption><b>Split By: Amount</b>: isi jumlah tiap divisi.</figcaption></figure>
		<figure><img src="/assets/imogi_finance/guide/ich-percent.png?v=1" alt=""><figcaption><b>Split By: Percentage</b>: isi
		<i>Amount to Charge</i> dan persen tiap divisi (total 100%).</figcaption></figure>
		<ul class="imf-fx-list">
			<li><b>Charged From</b>: divisi yang membayar. <b>Expense Account</b>: akun default untuk semua baris.</li>
			<li><b>Source Document</b> (opsional): dokumen asal biayanya (Purchase Invoice, Journal Entry, Payment Voucher, Expense Request).</li>
			<li>Saat Submit, anggaran tiap divisi yang dibebani dicek.</li>
		</ul>

		<h3 id="imf-ich-approval">2. Approval</h3>
		<figure><img src="/assets/imogi_finance/guide/ich-approve.png?v=1" alt=""><figcaption>Approver tiap divisi menyetujui bagiannya
		sendiri. Sesuai aturan Expense Request di Approval Setting divisi itu.</figcaption></figure>
		<figure><img src="/assets/imogi_finance/guide/ich-approval.png?v=1" alt=""><figcaption>Siapa ditunggu, per divisi.</figcaption></figure>
		<figure><img src="/assets/imogi_finance/guide/ich-posted.png?v=1" alt=""><figcaption>Semua setuju: <b>Journal Entry</b> dibuat
		otomatis. Biaya keluar dari divisi pembayar, masuk ke divisi pemakai.</figcaption></figure>

		<h3>Daftar</h3>
		<figure><img src="/assets/imogi_finance/guide/ich-list.png?v=1" alt=""></figure>

		<h3>Tanya jawab</h3>
		<details class="imf-fx-faq"><summary>Satu divisi menolak?</summary><p>Seluruhnya Rejected. <i>Cancel</i> → <i>Amend</i> → Submit lagi.</p></details>
		<details class="imf-fx-faq"><summary>Status Approved, belum Posted?</summary><p>Jurnalnya gagal dibuat. Finance klik <b>Post</b>.</p></details>
		<details class="imf-fx-faq"><summary>“Not 100%”?</summary><p>Persen semua baris harus berjumlah 100%.</p></details>
		<details class="imf-fx-faq"><summary>Baris langsung Approved?</summary><p>Divisi yang dibebani belum punya approver Expense Request, jadi barisnya langsung disetujui.</p></details>
		<details class="imf-fx-faq"><summary>Salah setelah Posted?</summary><p><i>Cancel</i>: jurnalnya ikut batal.</p></details>`,
	},

	"budget-request-reason": {
		section: "Budget Control",
		title: "Budget Request Reason",
		html: `
		<p class="imf-lead">Daftar alasan untuk Additional Budget Request dan Budget Reclass Request. Diatur oleh Accounts Manager.</p>
		<p>${list("Budget Request Reason", "Buka daftar")}</p>
		<figure><img src="/assets/imogi_finance/guide/brreason-list.png?v=1" alt=""></figure>
		<ul class="imf-fx-list">
			<li><b>Reason</b>: maksimal 22 huruf, supaya terbaca utuh di Outstanding Approvals.</li>
			<li><b>Applies To</b>: muncul di Additional Budget Request atau Budget Reclass Request.</li>
			<li><b>Disabled</b>: sembunyikan dari pilihan tanpa menghapus.</li>
		</ul>`,
	},

	"budget-variance": {
		section: "Budget Control",
		title: "Budget Variance",
		html: `
		<p class="imf-lead">Perbandingan anggaran dengan realisasi per divisi dan akun, per bulan.</p>
		<p><a href="#" class="btn btn-xs btn-default" data-open="report:Budget Variance Report">Buka laporan</a></p>

		<figure><img src="/assets/imogi_finance/guide/bv-report.png?v=1" alt=""><figcaption>Grafik: anggaran (biru muda) vs realisasi
		(biru) tiap bulan. Arahkan mouse ke batang untuk angka lengkap.</figcaption></figure>
		<table class="imf-table imf-fx-compact">
			<tr><th>Total Budget</th><td>Anggaran periode yang dipilih.</td></tr>
			<tr><th>Total Actual</th><td>Biaya yang sudah dibukukan.</td></tr>
			<tr><th>Total Variance</th><td>Sisa: Budget − Actual. <span style="color: var(--red-600)">Merah</span> = terlampaui.</td></tr>
		</table>

		<h3>Filter</h3>
		<ul class="imf-fx-list">
			<li><b>From / To</b>: tahun anggaran. <b>Period</b>: Monthly, Quarterly, Half-Yearly, atau Yearly.</li>
			<li><b>Cost Center</b> + <b>Dimension Filter</b>: pilih divisi tertentu saja.</li>
			<li><b>Show Cumulative Amount</b>: grafik menumpuk dari awal tahun.</li>
		</ul>
		<p class="imf-note">Beda dengan ${topic_link("budget-control-dashboard", "Budget Control Dashboard")}: di sini hanya yang sudah dibukukan,
		tanpa yang masih dicadangkan (Reserved).</p>`,
	},

	"cost-center": {
		section: "Budget Control",
		title: "Cost Center",
		html: `
		<p class="imf-lead">Divisi tempat biaya, anggaran, dan approval dicatat. Disusun sebagai pohon. Diatur oleh Accounts Manager.</p>
		<p><a href="#" class="btn btn-xs btn-default" data-open="list:Cost Center">Buka Cost Center</a></p>

		<figure><img src="/assets/imogi_finance/guide/cc-tree.png?v=1" alt=""><figcaption>Folder = grup (cabang, Head Office).
		Bulat = divisi. Klik item untuk <b>Edit</b>, <b>Add Child</b>, atau <b>Delete</b>. <b>Expand</b> membuka semua.</figcaption></figure>
		<ul class="imf-fx-list">
			<li>Dokumen (ER, Payment Voucher, invoice, anggaran) selalu memakai <b>divisi</b>, bukan cabang / grup.</li>
			<li>Approval Setting dan laporan mengikuti pohon ini: setting cabang berlaku untuk semua divisi di bawahnya.</li>
			<li>Baris baru di ER / Payment Voucher terisi divisi cabang pembuatnya (dari data Branch).</li>
		</ul>

		<h3>Form</h3>
		<figure><img src="/assets/imogi_finance/guide/cc-form.png?v=1" alt=""></figure>
		<ul class="imf-fx-list">
			<li><b>Parent Cost Center</b>: induknya. <b>Is Group</b>: grup (punya anak). <b>Disabled</b>: tidak bisa dipilih lagi.</li>
			<li><b>Update Cost Center Name / Number</b>: ganti nama. <b>Convert to Group</b>: jadikan grup.</li>
			<li><b>Reports</b>: Budget Variance dan General Ledger divisi ini.</li>
		</ul>`,
	},

	"budget-control-settings": {
		section: "Budget Control",
		title: "Budget Control Settings",
		html: `
		<p class="imf-lead">Pengaturan kontrol anggaran. Diatur oleh Accounts Manager.</p>
		<p><a href="#" class="btn btn-xs btn-default" data-open="form:Budget Control Settings">Buka setting</a></p>
		<figure><img src="/assets/imogi_finance/guide/bcs-form.png?v=1" alt=""></figure>
		<table class="imf-table imf-fx-compact">
			<tr><th>Budget check on submit</th><td>Nyalakan untuk mengecek anggaran saat Expense Request / Payment Voucher di-Submit.
			Mati: tab Budget hanya informasi.</td></tr>
			<tr><th>Budget requests in use</th><td>Additional Budget Request dan Budget Reclass Request. Mati: menunya hilang dan
			tidak bisa dibuat baru.</td></tr>
			<tr><th>Budget Override Role</th><td>Pengguna dengan role ini tetap bisa Submit walau anggaran <i>Stop</i>, hanya diberi
			peringatan. Role-nya diberikan di form User.</td></tr>
			<tr><th>Default control action</th><td>Aturan Stop / Warn / Ignore awal untuk Budget Plan baru.</td></tr>
		</table>`,
	},

	"deferred-expense-tracker": {
		section: "Deferred Expense",
		title: "Deferred Expense Tracker",
		html: `
		<p class="imf-lead">Semua biaya dibayar di muka (dari Purchase Invoice dan Payment Voucher): berapa yang sudah dibebankan dan sisanya.</p>
		<p><a href="#" class="btn btn-xs btn-default" data-open="report:Deferred Expense Tracker">Buka laporan</a></p>

		<figure><img src="/assets/imogi_finance/guide/det-report.png?v=1" alt=""><figcaption><b>Months</b> 9/12 = 9 dari 12 bulan sudah
		dibebankan. <b>Remaining</b> = sisa di akun dibayar di muka.</figcaption></figure>
		<ul class="imf-fx-list">
			<li><b>As Of</b>: posisi per tanggal. <b>Prepaid Account</b> dan <b>Status</b> (Running, Not Started, Completed): saring.</li>
			<li>Klik nomor dokumen untuk membukanya.</li>
		</ul>

		<h3>Per Month</h3>
		<figure><img src="/assets/imogi_finance/guide/det-month.png?v=1" alt=""><figcaption>Nyalakan <b>Per Month</b>: satu baris per bulan.</figcaption></figure>
		<table class="imf-table imf-fx-compact imf-fx-status">
			<tr><th><span class="imf-step green">Booked</span></th><td>Sudah dibebankan. <i>On the invoice</i> = otomatis lewat Purchase Invoice.</td></tr>
			<tr><th><span class="imf-step orange">Due</span></th><td>Bulannya sudah lewat, belum dibukukan. Otomatis di awal bulan berikutnya.</td></tr>
			<tr><th><span class="imf-step gray">Upcoming</span></th><td>Bulan yang akan datang.</td></tr>
		</table>
		<p><b>Book Due Months</b>: bukukan semua yang <i>Due</i> sekarang tanpa menunggu.</p>`,
	},

	"deferred-expense-settings": {
		section: "Deferred Expense",
		title: "Deferred Expense Settings",
		html: `
		<p class="imf-lead">Akun biaya yang boleh dibayar di muka. Diatur oleh Accounts Manager.</p>
		<p><a href="#" class="btn btn-xs btn-default" data-open="form:Deferred Expense Settings">Buka setting</a></p>
		<figure><img src="/assets/imogi_finance/guide/des-form.png?v=1" alt=""></figure>
		<ul class="imf-fx-list">
			<li><b>Enable Deferred Expense</b>: mati = kolom Deferred di dokumen tidak bisa dipakai.</li>
			<li><b>Expense Account</b> → <b>Prepaid Account</b>: biaya ditampung di akun dibayar di muka, lalu dipindah per bulan.</li>
			<li><b>Months</b>: lama default (bisa diubah per dokumen). <b>Disabled</b>: nonaktifkan satu akun.</li>
		</ul>`,
	},

	"cash-bank-daily-report": {
		section: "Cash & Bank",
		title: "Cash Bank Daily Report",
		html: `
		<p class="imf-lead">Laporan harian satu rekening kas / bank: saldo awal, uang masuk dan keluar, saldo akhir. Setelah disetujui,
		hari itu ditutup.</p>
		<p>${open("Cash Bank Daily Report", "+ Buat laporan")} ${list("Cash Bank Daily Report", "Lihat daftar")}</p>

		<div class="imf-fx-flow">
			<div class="imf-fx-card"><span class="imf-fx-num">1</span><b>Buat</b><span class="imf-fx-who">Kasir</span>
				<p>Pilih rekening dan tanggal, <i>Save</i>.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">2</span><b>Submit</b><span class="imf-fx-who">Kasir</span>
				<p>Hari ditutup, dikirim ke approver.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">3</span><b>Approve</b><span class="imf-fx-who">Approver</span>
				<p>Status <i>Closed</i>.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">4</span><b>Cetak</b><span class="imf-fx-who">Kasir</span>
				<p>Ditandatangani.</p></div>
		</div>
		<div class="imf-steps">
			<span class="imf-step gray">Draft</span><span class="imf-arrow">→</span>
			<span class="imf-step orange">Pending Approval</span><span class="imf-arrow">→</span>
			<span class="imf-step green">Closed</span>
		</div>

		<h3>Isi</h3>
		<figure><img src="/assets/imogi_finance/guide/cbr-form.png?v=1" alt=""><figcaption>Saldo dan transaksi diambil otomatis dari
		pembukuan. Ada transaksi baru sebelum Submit? Klik <b>Refresh</b>.</figcaption></figure>
		<ul class="imf-fx-list">
			<li>Satu laporan per rekening per hari. Tanggal tidak boleh di masa depan.</li>
			<li>Hari sebelumnya yang ada transaksi harus ditutup dulu, berurutan.</li>
			<li>Approver dan yang mengetahui diatur di ${topic_link("cash-bank-settings", "Cash Bank Settings")}.</li>
		</ul>

		<h3>Approve</h3>
		<figure><img src="/assets/imogi_finance/guide/cbr-approve.png?v=1" alt=""><figcaption>Approver mendapat notifikasi, membuka
		laporan, lalu <b>Approve</b>.</figcaption></figure>

		<h3>Cetak</h3>
		<figure><img src="/assets/imogi_finance/guide/cbr-print.png?v=1" alt=""><figcaption>Hanya bisa dicetak setelah <i>Closed</i>.
		Tanda tangan: dibuat, disetujui, diketahui.</figcaption></figure>

		<h3>Daftar</h3>
		<figure><img src="/assets/imogi_finance/guide/cbr-list.png?v=1" alt=""></figure>

		<h3>Tanya jawab</h3>
		<details class="imf-fx-faq"><summary>“Day Closed” saat posting / cancel transaksi?</summary><p>Tanggal itu sudah ditutup.
		Pakai tanggal lain, atau <i>Cancel</i> laporan hari itu untuk membukanya kembali.</p></details>
		<details class="imf-fx-faq"><summary>“Days Not Closed”?</summary><p>Tutup dulu hari sebelumnya yang ada transaksinya.</p></details>
		<details class="imf-fx-faq"><summary>“Reported Already”?</summary><p>Rekening dan tanggal itu sudah punya laporan.</p></details>
		<details class="imf-fx-faq"><summary>“Not Closed Yet” saat cetak?</summary><p>Tunggu sampai approver menyetujui.</p></details>`,
	},

	"transfer-application": {
		section: "Cash & Bank",
		title: "Transfer Application",
		html: `
		<p class="imf-lead">Satu permohonan untuk membayar banyak tagihan sekaligus lewat transfer bank.</p>
		<p>${open("Transfer Application", "+ Buat permohonan")} ${list("Transfer Application", "Lihat daftar")}</p>

		<div class="imf-fx-flow">
			<div class="imf-fx-card"><span class="imf-fx-num">1</span><b>Ajukan</b><span class="imf-fx-who">Finance</span>
				<p>Pilih tagihan yang dibayar. <i>Submit</i>.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">2</span><b>Disetujui</b><span class="imf-fx-who">Approver</span>
				<p>Approve per level.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">3</span><b>Transfer</b><span class="imf-fx-who">Finance</span>
				<p>Cetak, transfer di bank.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">4</span><b>Catat</b><span class="imf-fx-who">Finance</span>
				<p><i>Create Payment Entries</i>, Submit.</p></div>
		</div>
		<div class="imf-steps">
			<span class="imf-step gray">Draft</span><span class="imf-arrow">→</span>
			<span class="imf-step orange">Pending Approval</span><span class="imf-arrow">→</span>
			<span class="imf-step blue">Approved</span><span class="imf-arrow">→</span>
			<span class="imf-step orange">Partially Paid</span><span class="imf-arrow">→</span>
			<span class="imf-step green">Paid</span>
			<span class="imf-fx-or">atau</span><span class="imf-step red">Rejected</span>
		</div>

		<h3>Tab di form</h3>
		<div class="imf-fx-tabstrip">
			<a href="#imf-ta-details">Details</a>
			<a href="#imf-ta-approval">Approval</a>
		</div>

		<h3 id="imf-ta-details">1. Details</h3>
		<figure><img src="/assets/imogi_finance/guide/ta-form.png?v=1" alt=""></figure>
		<ul class="imf-fx-list">
			<li><b>Pay From</b>: rekening perusahaan (default dari setting). <b>Transfer On</b>: tanggal rencana transfer.</li>
			<li><b>Transfers</b>: satu baris per tagihan. Penerima, bank, dan rekening terisi dari data Supplier / Employee.</li>
			<li><b>Cost Center</b>: menentukan approver. Terisi sendiri bila semua tagihan dari divisi yang sama.</li>
		</ul>
		<figure><img src="/assets/imogi_finance/guide/ta-line.png?v=1" alt=""><figcaption>Klik baris: <b>Pays</b> (Purchase Invoice, Expense Request,
		dll), dokumennya, jumlah (maksimal sisa tagihan), dan rekening tujuan.</figcaption></figure>
		<p>Yang bisa dibayar diatur di ${topic_link("transfer-application-settings", "Transfer Application Settings")}: Purchase Invoice,
		Expense Request (lewat invoice-nya), uang muka PO, Expense Claim, atau tanpa dokumen.</p>

		<h3 id="imf-ta-approval">2. Approval</h3>
		<div class="imf-fx-levels">
			<div><span class="imf-fx-amt">&lt; Rp 50 jt</span><b>1 orang</b><span>Rina Wulandari</span></div>
			<div><span class="imf-fx-amt">≥ Rp 50 jt</span><b>2 orang</b><span>+ Hendra Gunawan</span></div>
			<div><span class="imf-fx-amt">Diatur di</span><b>Approval Setting</b><span>Baris <i>Transfer Application</i></span></div>
		</div>
		<p>Tombol <b>Approve</b> / <b>Reject</b> muncul untuk approver yang ditunggu; tugasnya juga di
		<a href="#" data-open="report:Outstanding Approvals">Outstanding Approvals</a>.</p>

		<h3>Cetak</h3>
		<figure><img src="/assets/imogi_finance/guide/ta-print.png?v=1" alt=""><figcaption>Formulir untuk bank: dikelompokkan per penerima
		dengan subtotal.</figcaption></figure>

		<h3>Setelah Approved</h3>
		<ul class="imf-fx-list">
			<li><b>Create Payment Entries</b>: satu Payment Entry draft per penerima. Periksa, lalu Submit satu per satu.
			Status ikut menjadi <i>Partially Paid</i> / <b>Paid</b>.</li>
			<li><b>View → Export to Excel</b> (bila diaktifkan): daftar transfer untuk upload ke internet banking.</li>
			<li><b>View → Payment Entries</b>: lihat pembayarannya.</li>
			<li>Rekening koran: dicocokkan di Bank Reconciliation, atau otomatis bila <i>Match Bank Transactions</i> menyala.</li>
		</ul>

		<h3>Tanya jawab</h3>
		<details class="imf-fx-faq"><summary>“Bank Details Missing”?</summary><p>Isi bank dan nomor rekening di baris, atau di data Supplier (Bank Details).</p></details>
		<details class="imf-fx-faq"><summary>“More Than Outstanding”?</summary><p>Jumlah melebihi sisa tagihan.</p></details>
		<details class="imf-fx-faq"><summary>“No Invoice Yet”?</summary><p>Expense Request itu belum punya Purchase Invoice.</p></details>
		<details class="imf-fx-faq"><summary>“A line cannot pay a …”?</summary><p>Jenis dokumen itu belum diizinkan di Transfer Application Settings.</p></details>
		<details class="imf-fx-faq"><summary>“Already Paid” saat Cancel?</summary><p>Cancel dulu Payment Entry-nya.</p></details>`,
	},

	"bank-account": {
		section: "Cash & Bank",
		title: "Bank Account",
		html: `
		<p class="imf-lead">Rekening bank milik perusahaan. Rekening supplier / customer dicatat di form Supplier / Customer
		(Bank Details), rekening karyawan di form Employee.</p>
		<p>${list("Bank Account", "Lihat daftar")}</p>
		<figure><img src="/assets/imogi_finance/guide/ba-list.png?v=1" alt=""></figure>

		<h3>Isi</h3>
		<figure><img src="/assets/imogi_finance/guide/ba-form.png?v=1" alt=""><figcaption>Atas: transaksi yang memakai rekening ini
		(mis. Bank Transaction dari rekening koran).</figcaption></figure>
		<ul class="imf-fx-list">
			<li><b>Company Account</b>: akun buku besarnya (mis. <i>1121.001 - Bank BCA</i>). <b>Bank</b>, <b>Bank Account No</b>, <b>Branch Code</b>.</li>
			<li><b>Is Default Account</b>: rekening utama. <b>Is Company Account</b> selalu menyala.</li>
			<li><b>Statement PDF Password</b>: kata sandi PDF rekening koran, disimpan terenkripsi.</li>
		</ul>`,
	},

	"bank-transaction": {
		section: "Cash & Bank",
		title: "Bank Transaction",
		html: `
		<p class="imf-lead">Satu baris rekening koran. Dibuat otomatis dari ${topic_link("bank-statement-import", "Bank Statement Import")},
		lalu dicocokkan dengan transaksi di sistem.</p>
		<p>${list("Bank Transaction", "Lihat daftar")}</p>
		<figure><img src="/assets/imogi_finance/guide/bt-list.png?v=1" alt=""><figcaption>Uang masuk hijau, keluar merah.</figcaption></figure>
		<table class="imf-table imf-fx-compact imf-fx-status">
			<tr><th><span class="imf-step orange">Unreconciled</span></th><td>Belum dicocokkan dengan transaksi di sistem.</td></tr>
			<tr><th><span class="imf-step green">Reconciled</span></th><td>Sudah cocok seluruhnya.</td></tr>
		</table>

		<h3>Isi</h3>
		<figure><img src="/assets/imogi_finance/guide/bt-form.png?v=1" alt=""></figure>
		<ul class="imf-fx-list">
			<li><b>Payment Entries</b>: transaksi sistem yang dicocokkan (Payment Entry, Journal Entry). <b>Unallocated</b> = sisa yang belum cocok.</li>
			<li><b>Unreconcile Transaction</b>: lepas pencocokannya bila salah.</li>
			<li>Pencocokan dilakukan di ${topic_link("bank-reconciliation-tool", "Bank Reconciliation Tool")}. Pembayaran dari Transfer
			Application bisa dicocokkan otomatis (Transfer Application Settings).</li>
		</ul>`,
	},

	"bank-statement-import": {
		section: "Cash & Bank",
		title: "Bank Statement Import",
		html: `
		<p class="imf-lead">Upload rekening koran dari bank apa adanya. Setiap barisnya menjadi ${topic_link("bank-transaction", "Bank Transaction")}.</p>
		<p>${open("Bank Statement Import", "+ Import rekening koran")} ${list("Bank Statement Import", "Lihat daftar")}</p>

		<div class="imf-fx-flow">
			<div class="imf-fx-card"><span class="imf-fx-num">1</span><b>Rekening</b><span class="imf-fx-who">Finance</span>
				<p>Pilih Bank Account, <i>Save</i>.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">2</span><b>Upload</b><span class="imf-fx-who">Finance</span>
				<p>File CSV dari internet banking.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">3</span><b>Cek</b><span class="imf-fx-who">Finance</span>
				<p>Lihat Preview.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">4</span><b>Import</b><span class="imf-fx-who">Finance</span>
				<p><i>Start Import</i>.</p></div>
		</div>

		<h3>Upload &amp; cek</h3>
		<figure><img src="/assets/imogi_finance/guide/bsi-2.png?v=1" alt=""><figcaption>Kartu file: nomor rekening, periode, jumlah
		transaksi. <b>Replace</b> / <b>Remove</b> untuk ganti file. Preview: baris yang akan dibuat.</figcaption></figure>
		<table class="imf-table imf-fx-compact">
			<tr><th>BCA</th><td>KlikBCA Bisnis, Mutasi Rekening (CSV).</td></tr>
			<tr><th>Permata</th><td>PermataNet (CSV). Nama file diawali nomor rekening, mis. <i>00701859170 16 oktober 2026.csv</i>.</td></tr>
		</table>
		<p>Dicek otomatis: file milik rekening yang dipilih, totalnya cocok, dan belum pernah di-import.
		<b>Other import options</b>: format lain (template ERPNext).</p>

		<h3>Hasil</h3>
		<figure><img src="/assets/imogi_finance/guide/bsi-4.png?v=1" alt=""><figcaption>Berhasil: <b>Go to Bank Transaction List</b>.
		Lanjut cocokkan di ${topic_link("bank-reconciliation-tool", "Bank Reconciliation Tool")}.</figcaption></figure>

		<h3>Daftar</h3>
		<figure><img src="/assets/imogi_finance/guide/bsi-list.png?v=1" alt=""></figure>

		<h3>Tanya jawab</h3>
		<details class="imf-fx-faq"><summary>“Another Account's / Bank's Statement”?</summary><p>File itu milik rekening lain. Pilih Bank Account yang benar.</p></details>
		<details class="imf-fx-faq"><summary>“Already Imported”?</summary><p>Baris-baris itu sudah ada. Tidak di-import dua kali.</p></details>
		<details class="imf-fx-faq"><summary>“Statement Does Not Add Up”?</summary><p>Total di file tidak cocok. Unduh ulang dari bank.</p></details>
		<details class="imf-fx-faq"><summary>“Unreadable / Empty Statement”?</summary><p>Format tidak dikenal atau tidak ada transaksi. Pakai file CSV asli dari bank.</p></details>`,
	},

	"bank-reconciliation-tool": {
		section: "Cash & Bank",
		title: "Bank Reconciliation Tool",
		html: `
		<p class="imf-lead">Mencocokkan baris rekening koran dengan transaksi di sistem, sampai saldo bank = saldo pembukuan.</p>
		<p><a href="#" class="btn btn-xs btn-default" data-open="form:Bank Reconciliation Tool">Buka tool</a></p>

		<div class="imf-fx-flow">
			<div class="imf-fx-card"><span class="imf-fx-num">1</span><b>Pilih</b><span class="imf-fx-who">Finance</span>
				<p>Rekening, periode, saldo akhir bank.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">2</span><b>Ambil</b><span class="imf-fx-who">Finance</span>
				<p><i>Get Unreconciled Entries</i>.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">3</span><b>Cocokkan</b><span class="imf-fx-who">Finance</span>
				<p>Tiap baris: <i>Actions</i>.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">4</span><b>Selesai</b><span class="imf-fx-who">Finance</span>
				<p><i>Difference</i> = 0.</p></div>
		</div>

		<figure><img src="/assets/imogi_finance/guide/brt-main.png?v=1" alt=""><figcaption><b>Closing Balance</b>: saldo akhir di
		rekening koran. <b>Difference</b>: selisih yang belum dicocokkan.</figcaption></figure>
		<ul class="imf-fx-list">
			<li><b>Auto Reconcile</b>: cocokkan otomatis yang jumlah dan referensinya sama.</li>
			<li><b>Upload Bank Statement</b>: ke ${topic_link("bank-statement-import", "Bank Statement Import")}.</li>
			<li><b>Filter by Reference Date</b>: pakai tanggal referensi, bukan tanggal posting.</li>
		</ul>

		<h3>Actions: tiga pilihan</h3>
		<figure><img src="/assets/imogi_finance/guide/brt-match.png?v=1" alt=""><figcaption><b>Match against voucher</b>: pilih transaksi
		yang cocok, lalu <b>Reconcile</b>. <i>Look in</i>: jenis dokumen yang dicari. <i>Exact amount only</i>: jumlah persis sama saja.</figcaption></figure>
		<figure><img src="/assets/imogi_finance/guide/brt-create.png?v=1" alt=""><figcaption><b>Create voucher</b>: belum ada transaksinya
		(mis. biaya admin bank): buat Payment Entry / Journal Entry langsung dari sini.</figcaption></figure>
		<figure><img src="/assets/imogi_finance/guide/brt-update.png?v=1" alt=""><figcaption><b>Update bank transaction</b>: lengkapi
		referensi dan pihaknya tanpa mencocokkan.</figcaption></figure>
		<p>Setelah cocok, <b>Clearance Date</b> di Payment Entry / Journal Entry terisi.</p>`,
	},

	"cash-bank-settings": {
		section: "Cash & Bank",
		title: "Cash Bank Settings",
		html: `
		<p class="imf-lead">Siapa yang menyetujui dan mengetahui ${topic_link("cash-bank-daily-report", "Cash Bank Daily Report")}
		tiap rekening. Diatur oleh Accounts Manager.</p>
		<p><a href="#" class="btn btn-xs btn-default" data-open="form:Cash Bank Settings">Buka setting</a></p>
		<figure><img src="/assets/imogi_finance/guide/cbs-form.png?v=1" alt=""></figure>
		<ul class="imf-fx-list">
			<li>Satu baris per rekening kas / bank.</li>
			<li><b>Approved By</b>: menerima laporan dan menutup harinya. Bisa siapa saja; laporannya dibagikan otomatis kepadanya.</li>
			<li><b>Acknowledged By</b>: ikut tanda tangan di cetakan.</li>
		</ul>`,
	},

	"transfer-application-settings": {
		section: "Cash & Bank",
		title: "Transfer Application Settings",
		html: `
		<p class="imf-lead">Pengaturan ${topic_link("transfer-application", "Transfer Application")}. Diatur oleh Accounts Manager.</p>
		<p><a href="#" class="btn btn-xs btn-default" data-open="form:Transfer Application Settings">Buka setting</a></p>
		<figure><img src="/assets/imogi_finance/guide/tas-form.png?v=1" alt=""></figure>
		<table class="imf-table imf-fx-compact">
			<tr><th>Paying</th><td>Rekening default, Mode of Payment untuk Payment Entry-nya, dan jabatan di bawah tanda tangan cetakan.</td></tr>
			<tr><th>What a Line Pays</th><td>Dokumen yang boleh dibayar: Purchase Invoice, Expense Request, uang muka PO, Expense Claim,
			atau tanpa dokumen.</td></tr>
			<tr><th>Export to Excel</th><td>Tombol unduh daftar transfer untuk internet banking.</td></tr>
			<tr><th>Match Bank Transactions</th><td>Baris rekening koran langsung dicocokkan dengan Payment Entry-nya bila jumlahnya
			sama (selisih maksimal <i>Match Tolerance</i>, untuk biaya bank) dan tanggalnya dalam seminggu.</td></tr>
		</table>`,
	},

	"customer-receipt": {
		section: "Billing & Collection",
		title: "Customer Receipt",
		html: `
		<p class="imf-lead">Kuitansi tagihan ke customer, sebelum mereka membayar. Pembayaran customer dicatat lewat kuitansi ini.</p>
		<p>${open("Customer Receipt", "+ Buat kuitansi")} ${list("Customer Receipt", "Lihat daftar")}</p>

		<div class="imf-fx-flow">
			<div class="imf-fx-card"><span class="imf-fx-num">1</span><b>Buat</b><span class="imf-fx-who">Kasir</span>
				<p>Dari Sales Invoice / Sales Order.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">2</span><b>Issue</b><span class="imf-fx-who">Kasir</span>
				<p><i>Submit</i>, cetak, serahkan.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">3</span><b>Dibayar</b><span class="imf-fx-who">Kasir</span>
				<p><i>Create Payment Entry</i>.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">4</span><b>Lunas</b><span class="imf-fx-who">Otomatis</span>
				<p>Status <i>Paid</i>.</p></div>
		</div>
		<div class="imf-steps">
			<span class="imf-step gray">Draft</span><span class="imf-arrow">→</span>
			<span class="imf-step blue">Issued</span><span class="imf-arrow">→</span>
			<span class="imf-step orange">Partially Paid</span><span class="imf-arrow">→</span>
			<span class="imf-step green">Paid</span>
		</div>

		<h3>Membuat</h3>
		<figure><img src="/assets/imogi_finance/guide/cr-si-create.png?v=1" width="580" alt=""><figcaption>Di Sales Invoice / Sales Order:
		<b>Create → Customer Receipt</b>. <b>View → Customer Receipts</b>: kuitansi customer itu.</figcaption></figure>
		<figure><img src="/assets/imogi_finance/guide/cr-form.png?v=1" alt=""></figure>
		<ul class="imf-fx-list">
			<li><b>Bill For</b>: Sales Invoice, atau Sales Order untuk uang muka sebelum invoice.</li>
			<li><b>Invoices / Orders</b>: boleh beberapa invoice customer yang sama, satu cabang. <b>To Collect</b> maksimal sisa tagihan.</li>
			<li><b>Branch</b> terisi dari divisi invoice. <b>Customer Ref No</b>: nomor PO customer.</li>
			<li><b>Materai</b>: wajib bila di atas batas di setting. <i>Physical</i> ditempel di cetakan, <i>E-materai</i> dicatat nomornya.</li>
		</ul>

		<h3>Pembayaran</h3>
		<figure><img src="/assets/imogi_finance/guide/pe-receipt-dialog.png?v=2" width="575" alt=""><figcaption><b>Create Payment Entry</b>:
		jumlah, cara bayar, rekening tujuan. Payment Entry draft dibuat, lalu di-Submit.</figcaption></figure>
		<ul class="imf-fx-list">
			<li>Customer yang punya kuitansi terbuka <b>wajib</b> membayar lewat kuitansinya (Customer Receipt Settings).</li>
			<li>Bagian <b>Payments</b> di kuitansi dan status Paid / Outstanding ikut ter-update. <b>View → Payment Entries</b>: daftarnya.</li>
			<li><b>Record E-materai</b> (bila e-materai): isi nomor seri, tanggal, gambar. Biayanya dijurnal otomatis.</li>
		</ul>

		<h3>Cetak</h3>
		<figure><img src="/assets/imogi_finance/guide/cr-print.png?v=1" alt=""><figcaption>Kuitansi: daftar faktur, terbilang, rekening
		tujuan transfer, kotak materai, dan tanda tangan.</figcaption></figure>

		<h3>Daftar</h3>
		<figure><img src="/assets/imogi_finance/guide/cr-list.png?v=1" alt=""></figure>

		<h3>Tanya jawab</h3>
		<details class="imf-fx-faq"><summary>“Several Branches”?</summary><p>Satu kuitansi untuk satu cabang. Pisahkan invoicenya.</p></details>
		<details class="imf-fx-faq"><summary>“More Than Outstanding”?</summary><p>To Collect melebihi sisa tagihan invoice.</p></details>
		<details class="imf-fx-faq"><summary>“Receipt Paid” saat Cancel?</summary><p>Cancel dulu Payment Entry-nya.</p></details>
		<details class="imf-fx-faq"><summary>Kirim surat permintaan transfer?</summary><p>Di Sales Invoice: <b>Create → Payment Letter</b>. Lihat ${topic_link("letter-template", "Letter Template")}.</p></details>`,
	},

	"customer-receipt-control": {
		section: "Billing & Collection",
		title: "Customer Receipt Control",
		html: `
		<p class="imf-lead">Pantau kuitansi yang belum lunas: siapa, berapa, dan sudah lewat jatuh tempo berapa lama.</p>
		<p><a href="#" class="btn btn-xs btn-default" data-open="report:Customer Receipt Control">Buka laporan</a></p>
		<figure><img src="/assets/imogi_finance/guide/crc-report.png?v=1" alt=""><figcaption>Yang paling lama lewat jatuh tempo di atas.
		Arahkan mouse ke nomor kuitansi: invoice dan pembayarannya.</figcaption></figure>
		<ul class="imf-fx-list">
			<li><b>Status</b>: default <i>Open</i> (Issued + Partially Paid). Saring juga per cabang, customer, atau tanggal.</li>
			<li>Cari kuitansi lewat nomornya, nomor Sales Invoice / Sales Order, atau <b>Customer Ref No</b>.</li>
			<li><b>Collected</b>: total yang sudah dibayar dari kuitansi yang tampil.</li>
		</ul>`,
	},

	"e-materai-register": {
		section: "Billing & Collection",
		title: "E-materai Register",
		html: `
		<p class="imf-lead">Daftar kuitansi dengan e-materai: yang sudah dicatat dan yang belum, beserta biayanya.</p>
		<p><a href="#" class="btn btn-xs btn-default" data-open="report:E-materai Register">Buka laporan</a></p>
		<figure><img src="/assets/imogi_finance/guide/emr-report.png?v=1" alt=""></figure>
		<table class="imf-table imf-fx-compact">
			<tr><th>Recorded</th><td>Nomor seri sudah dicatat (<i>Record E-materai</i> di kuitansi), biayanya sudah dijurnal.</td></tr>
			<tr><th>To Record</th><td>Kuitansi e-materai yang nomor serinya belum dicatat.</td></tr>
			<tr><th>Cost Booked</th><td>Biaya e-materai yang dibukukan dalam periode.</td></tr>
		</table>`,
	},

	"letter-template": {
		section: "Billing & Collection",
		title: "Letter Template",
		html: `
		<p class="imf-lead">Isi surat permintaan pembayaran (Payment Letter) ke customer. Diatur oleh Accounts Manager.</p>
		<p>${list("Letter Template", "Lihat daftar")}</p>
		<figure><img src="/assets/imogi_finance/guide/lt-form.png?v=1" alt=""></figure>
		<ul class="imf-fx-list">
			<li><b>Branch</b>: template khusus cabang. Kosong = untuk cabang yang tidak punya template sendiri.</li>
			<li><b>Subject</b> dan <b>Body</b>: isi surat. Kata dalam <code>{{ }}</code> diganti otomatis (customer, faktur, jumlah, rekening).</li>
			<li><b>Header and Footer</b>: gambar kop dan kaki surat.</li>
		</ul>
		<h3>Hasilnya</h3>
		<figure><img src="/assets/imogi_finance/guide/lt-print.png?v=1" alt=""><figcaption>Di Sales Invoice: <b>Create → Payment Letter</b>.
		Rekening tujuan dan penanda tangan dari ${topic_link("customer-receipt-settings", "Customer Receipt Settings")}.</figcaption></figure>`,
	},

	"customer-receipt-settings": {
		section: "Billing & Collection",
		title: "Customer Receipt Settings",
		html: `
		<p class="imf-lead">Pengaturan kuitansi, materai, surat permintaan pembayaran, dan cabang. Diatur oleh Accounts Manager.</p>
		<p><a href="#" class="btn btn-xs btn-default" data-open="form:Customer Receipt Settings">Buka setting</a></p>
		<figure><img src="/assets/imogi_finance/guide/crs-form.png?v=1" alt=""></figure>
		<table class="imf-table imf-fx-compact">
			<tr><th>Receipts</th><td><i>Payments must go through a receipt</i>: pembayaran customer wajib lewat kuitansinya.
			<i>Allow a payment beyond its receipt</i>: boleh melebihi sisa kuitansi.</td></tr>
			<tr><th>Receipt Print</th><td>Judul, logo, dan catatan bawah di cetakan kuitansi.</td></tr>
			<tr><th>Materai</th><td>Pilihan materai (bebas / fisik saja / e-materai saja), batas wajib (Rp 5 jt), biaya, akun jurnal,
			penyedia, dan gambar default e-materai.</td></tr>
			<tr><th>Payment Letter</th><td>Rekening tujuan transfer, penanda tangan, dan template surat default.</td></tr>
		</table>
		<figure><img src="/assets/imogi_finance/guide/crs-branches.png?v=1" alt=""><figcaption><b>Branches</b>: grup Cost Center tiap cabang.
		Kuitansi, invoicenya, dan pembayarannya selalu satu cabang. <b>Default Branch</b> untuk yang tidak masuk grup mana pun.</figcaption></figure>`,
	},

	"tax-period-closing": {
		section: "Tax & Compliance",
		title: "Tax Period Closing",
		html: `
		<p class="imf-lead">Tutup PPN satu bulan: PPN Keluaran dikurangi PPN Masukan, sisanya PPN Kurang Bayar. Satu dokumen per bulan.</p>
		<p>${open("Tax Period Closing", "+ Tutup bulan")} ${list("Tax Period Closing", "Lihat daftar")}</p>

		<div class="imf-fx-flow">
			<div class="imf-fx-card"><span class="imf-fx-num">1</span><b>Buat</b><span class="imf-fx-who">Pajak</span>
				<p>Bulan lalu terisi otomatis.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">2</span><b>Periksa</b><span class="imf-fx-who">Pajak</span>
				<p>Semua faktur harus Verified.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">3</span><b>Submit</b><span class="imf-fx-who">Pajak</span>
				<p>Jurnal netting dibuat.</p></div>
			<div class="imf-fx-card"><span class="imf-fx-num">4</span><b>Setor</b><span class="imf-fx-who">Pajak</span>
				<p>Lewat ${topic_link("tax-payment-batch", "Tax Payment Batch")}.</p></div>
		</div>

		<figure><img src="/assets/imogi_finance/guide/tpc-form.png?v=1" alt=""><figcaption>Lembar kerja PPN bulan itu dan daftar faktur
		yang belum beres (klik untuk membukanya).</figcaption></figure>
		<ul class="imf-fx-list">
			<li><b>Submit</b> ditolak bila bulannya belum lewat atau masih ada faktur <i>to review</i>. Lebih bayar = kompensasi ke bulan depan.</li>
			<li><b>Lock the Month</b>: setelah Submit, Purchase Invoice, Sales Invoice dan Journal Entry di bulan itu tidak bisa diposting lagi.</li>
			<li><b>View → VAT Input / Output Register</b>: register bulan itu.</li>
		</ul>

		<h3>Daftar</h3>
		<figure><img src="/assets/imogi_finance/guide/tpc-list.png?v=1" alt=""></figure>

		<h3>Tanya jawab</h3>
		<details class="imf-fx-faq"><summary>Perlu koreksi bulan yang sudah ditutup?</summary><p>Cancel dulu penutupan bulan sesudahnya, lalu Cancel dan Amend bulan itu.</p></details>
		<details class="imf-fx-faq"><summary>Akun PPN-nya dari mana?</summary><p>Dari ${topic_link("tax-profile", "Tax Profile")} perusahaan.</p></details>`,
	},

	"tax-payment-batch": {
		section: "Tax & Compliance",
		title: "Tax Payment Batch",
		html: `
		<p class="imf-lead">Catat setoran pajak satu bulan: PPN, atau PPh per akun (PPh 23, PPh 4(2)). Jurnal bank dibuat otomatis.</p>
		<p>${open("Tax Payment Batch", "+ Catat setoran")} ${list("Tax Payment Batch", "Lihat daftar")}</p>
		<div class="imf-steps">
			<span class="imf-step gray">Draft</span><span class="imf-arrow">→</span>
			<span class="imf-step green">Paid</span><span class="imf-fx-or">atau</span>
			<span class="imf-step orange">Overdue</span><span class="imf-fx-or">/</span>
			<span class="imf-step yellow">Paid Late</span>
		</div>

		<figure><img src="/assets/imogi_finance/guide/tpb-form.png?v=1" alt=""><figcaption>Pilih pajak dan bulannya: <b>Owed</b> menunjukkan
		yang terutang, sudah disetor, sisa, dan jatuh temponya.</figcaption></figure>
		<ul class="imf-fx-list">
			<li><b>PPN</b>: dari ${topic_link("tax-period-closing", "Tax Period Closing")} yang sudah Submit (jatuh tempo akhir bulan berikutnya).
			<b>PPh</b>: potongan bulan itu di akun hutangnya (jatuh tempo tanggal 15).</li>
			<li><b>Proof of Payment</b>: Kode Billing, <b>NTPN</b> (16 karakter, wajib saat Submit), dan bukti setor.</li>
			<li>Submit: jurnal bank (hutang pajak ke rekening <b>Paid From</b>). Boleh dicicil, tidak boleh melebihi sisa.</li>
		</ul>

		<h3>Daftar</h3>
		<figure><img src="/assets/imogi_finance/guide/tpb-list.png?v=1" alt=""></figure>`,
	},

	"vat-input-register": {
		section: "Tax & Compliance",
		title: "VAT Input Register",
		html: `
		<p class="imf-lead">PPN Masukan sebulan, satu baris per Purchase Invoice, dengan status faktur pajaknya.</p>
		<p><a href="#" class="btn btn-xs btn-default" data-open="report:VAT Input Register">Buka laporan</a></p>
		<figure><img src="/assets/imogi_finance/guide/vin-report.png?v=1" alt=""><figcaption>Klik kartu <b>To Review</b>: hanya yang perlu
		dicek. Klik status: langsung ke faktur pajak / invoice-nya.</figcaption></figure>
		<table class="imf-table imf-fx-compact imf-fx-status">
			<tr><th><span class="indicator-pill green">Verified</span></th><td>Faktur pajak sudah diperiksa.</td></tr>
			<tr><th><span class="indicator-pill orange">Needs Review</span></th><td>Faktur belum diverifikasi.</td></tr>
			<tr><th><span class="indicator-pill red">Mismatch</span></th><td>DPP / PPN beda dengan faktur (angka merah, selisihnya saat mouse di atasnya).</td></tr>
			<tr><th><span class="indicator-pill red">No Tax Invoice</span></th><td>Belum ada faktur pajak.</td></tr>
			<tr><th><span class="indicator-pill gray">Journal</span></th><td>PPN dari jurnal (mis. faktur menyusul).</td></tr>
		</table>`,
	},

	"vat-output-register": {
		section: "Tax & Compliance",
		title: "VAT Output Register",
		html: `
		<p class="imf-lead">PPN Keluaran sebulan, satu baris per Sales Invoice. Status sama dengan ${topic_link("vat-input-register", "VAT Input Register")}.</p>
		<p><a href="#" class="btn btn-xs btn-default" data-open="report:VAT Output Register">Buka laporan</a></p>
		<figure><img src="/assets/imogi_finance/guide/vout-report.png?v=1" alt=""></figure>
		<h3>CoreTax XML</h3>
		<ul class="imf-fx-list">
			<li>Tombol <b>CoreTax XML</b>: file impor Faktur Pajak Keluaran untuk invoice yang belum punya faktur.</li>
			<li>Dicek dulu: NPWP perusahaan di ${topic_link("tax-profile", "Tax Profile")}, data pembeli, dan PPN sesuai kode transaksinya.</li>
			<li>Kode transaksi: dari invoice, template pajaknya, atau Tax Profile.</li>
		</ul>`,
	},

	"withholding-register": {
		section: "Tax & Compliance",
		title: "Withholding Register",
		html: `
		<p class="imf-lead">PPh yang dipotong dari supplier (PPh 23, PPh 4 ayat 2) per invoice: dasar bukti potong dan setoran PPh.</p>
		<p><a href="#" class="btn btn-xs btn-default" data-open="report:Tax Withholding Details">Buka laporan</a></p>
		<figure><img src="/assets/imogi_finance/guide/wh-report.png?v=2" alt=""><figcaption>Mouse di kategori: nama lengkapnya. Di supplier:
		NPWP-nya. Klik Voucher: invoice-nya.</figcaption></figure>
		<ul class="imf-fx-list">
			<li>Saring per supplier lewat <b>Party Type</b> lalu <b>Party</b>.</li>
			<li>PPh dipotong bila supplier / invoice punya <b>Tax Withholding Category</b>.</li>
			<li>Setor lewat ${topic_link("tax-payment-batch", "Tax Payment Batch")} (Tax = PPh, akun hutangnya).</li>
		</ul>`,
	},

	"tax-profile": {
		section: "Tax & Compliance",
		title: "Tax Profile",
		html: `
		<p class="imf-lead">Akun pajak dan identitas CoreTax per perusahaan. Dipakai register, penutupan bulan, dan setoran.</p>
		<p>${list("Tax Profile", "Lihat daftar")}</p>
		<figure><img src="/assets/imogi_finance/guide/tprof-form.png?v=1" alt=""></figure>
		<ul class="imf-fx-list">
			<li><b>PPN</b>: akun PPN Masukan, PPN Keluaran, dan Hutang PPN (terisi saran otomatis saat memilih company).</li>
			<li><b>PPh</b>: hanya tampilan. Akun hutangnya diatur di tiap <b>Tax Withholding Category</b>.</li>
			<li><b>CoreTax</b>: NPWP (16 digit), NITKU (22 digit), kode transaksi dan satuan default. NPWP wajib untuk CoreTax XML.</li>
		</ul>`,
	},

	"tax-invoice": {
		section: "Tax & Compliance",
		title: "Tax Invoice OCR Upload",
		html: `
		<p class="imf-lead">Faktur pajak (PDF) diupload sekali, dibaca otomatis, diperiksa, lalu dipilih di dokumen transaksinya.</p>
		<p>${list("Tax Invoice OCR Upload", "Buka daftar")}</p>
		<div class="imf-steps">
			<span class="imf-step gray">Upload</span><span class="imf-arrow">→</span>
			<span class="imf-step blue">Dibaca</span><span class="imf-arrow">→</span>
			<span class="imf-step orange">Needs Review</span><span class="imf-arrow">→</span>
			<span class="imf-step green">Verified</span><span class="imf-arrow">→</span>
			<span class="imf-step purple">Used</span>
		</div>

		<h3>Upload</h3>
		<figure><img src="/assets/imogi_finance/guide/ocr-list.png?v=1" alt=""><figcaption><b>Upload Tax Invoice</b>: pilih Type
		(<i>Input</i> dari supplier, <i>Output</i> ke customer), lalu satu atau banyak PDF. Satu PDF jadi satu data.</figcaption></figure>
		<figure><img src="/assets/imogi_finance/guide/tp-2-dialog.png" width="580" alt=""></figure>

		<h3>Periksa</h3>
		<figure><img src="/assets/imogi_finance/guide/ocr-form.png?v=1" alt=""><figcaption>Cocokkan isinya dengan PDF. Salah baca: ketik
		yang benar, Save. Benar: <b>Mark Verified</b>.</figcaption></figure>
		<ul class="imf-fx-list">
			<li>Setelah terbaca, namanya jadi nomor faktur. Gagal baca: alasannya di atas form, coba <b>Read Again</b> atau ketik manual.</li>
			<li><b>Rejected</b>: faktur salah / diganti, tidak bisa dipakai. <b>FP Status</b>: <i>Available</i>, atau <i>Used</i> dengan dokumennya.</li>
			<li>Tab <b>Connections</b>: Expense Request, Purchase Invoice, Sales Invoice yang memakainya.</li>
		</ul>

		<h3>Pakai di dokumen</h3>
		<p>Di tab <b>Tax Invoice</b> Expense Request, RFQ, Purchase Invoice atau Sales Invoice: pilih <b>Tax Invoice No</b>. Yang muncul hanya
		faktur perusahaan dan NPWP partner yang sama, Available, tidak Rejected. Purchase Invoice ber-PPN <b>wajib</b> punya faktur saat Submit.
		Lihat ${topic_link("purchase-invoice", "Purchase Invoice")}.</p>

		<h3>Tanya jawab</h3>
		<details class="imf-fx-faq"><summary>Faktur tidak muncul di pilihan?</summary><p>Cek Type, NPWP penjual = NPWP supplier, masih Available, tidak Rejected.</p></details>
		<details class="imf-fx-faq"><summary>“The PDF has no readable text”?</summary><p>PDF hasil scan: minta PDF asli e-Faktur, aktifkan Google Vision, atau ketik manual.</p></details>
		<details class="imf-fx-faq"><summary>Faktur pengganti?</summary><p>Upload yang baru, set yang lama Rejected, pilih yang baru di dokumen.</p></details>`,
	},

	"tax-invoice-ocr-settings": {
		section: "Tax & Compliance",
		title: "Tax Invoice OCR Settings",
		html: `
		<p class="imf-lead">Cara faktur pajak dibaca dan dicek. Diatur oleh Accounts Manager.</p>
		<p><a href="#" class="btn btn-xs btn-default" data-open="form:Tax Invoice OCR Settings">Buka setting</a></p>
		<figure><img src="/assets/imogi_finance/guide/ocrs-form.png?v=1" alt=""></figure>
		<ul class="imf-fx-list">
			<li><b>Reading</b>: nyalakan OCR. <i>PDF Text Only</i> gratis (PDF asli e-Faktur); <i>Google Vision</i> bisa scan / foto.</li>
			<li><b>Google Vision</b>: file kunci, endpoint, bahasa, jumlah halaman, dan <b>Test Connection</b> (Save dulu).</li>
			<li><b>Checks</b>: tolak nomor faktur ganda, dan batas selisih PPN yang dianggap pembulatan.</li>
		</ul>`,
	},
};

function add_styles() {
	if (document.getElementById("imf-guide-styles")) return;
	$(`<style id="imf-guide-styles">
		.imf-guide { display: flex; gap: 32px; align-items: flex-start; padding: 8px 24px 40px; }
		.imf-guide-nav { flex: 0 0 auto; min-width: 220px; position: sticky; top: 80px; display: flex; flex-direction: column; gap: 2px; }
		.imf-guide-tabs { display: flex; flex-wrap: wrap; gap: 0; margin: 4px 24px 12px; border-bottom: 1px solid var(--border-color); }
		.imf-guide-tab { padding: 10px 14px; border-bottom: 2px solid transparent; margin-bottom: -1px; color: var(--text-muted); white-space: nowrap; }
		.imf-guide-tab:hover { color: var(--text-color); text-decoration: none; }
		.imf-guide-tab.active { color: var(--at-sidebar-active-text, var(--primary)); border-bottom-color: var(--at-sidebar-active-text, var(--primary)); font-weight: 600; }
		.imf-guide-link { white-space: nowrap; padding: 8px 12px; border-radius: var(--border-radius-md); color: var(--text-color); }
		.imf-guide-link:hover { background: var(--subtle-fg); text-decoration: none; }
		.imf-guide-link.active { background: var(--at-sidebar-active-bg, var(--subtle-accent)); font-weight: 600; }
		.imf-guide-content { flex: 1; min-width: 0; max-width: 860px; font-size: var(--text-base); line-height: 1.6; }
		.imf-guide-content a:not(.btn) { color: var(--blue-600); }
		.imf-guide-content a:not(.btn):hover { text-decoration: underline; }
		.imf-guide-content h2 { font-size: var(--text-2xl); margin: 0 0 12px; }
		.imf-guide-content h3 { font-size: var(--text-lg); margin: 28px 0 10px; }
		.imf-lead { font-size: var(--text-md); color: var(--text-muted); }
		.imf-note { background: var(--subtle-fg); border-left: 3px solid var(--blue-500); padding: 8px 12px; border-radius: 4px; }
		.imf-table { width: 100%; border-collapse: collapse; margin: 8px 0 12px; }
		.imf-table th, .imf-table td { padding: 8px 12px; border-bottom: 1px solid var(--border-color); vertical-align: top; text-align: left; }
		.imf-table th { width: 32%; font-weight: 600; }
		.imf-flow li { margin-bottom: 4px; }
		.imf-guide-content figure { margin: 12px 0 18px; }
		.imf-guide-content figure img { max-width: 100%; border: 1px solid var(--border-color); border-radius: var(--border-radius-md); box-shadow: var(--shadow-sm); }
		.imf-guide-content figcaption { font-size: var(--text-sm); color: var(--text-muted); margin-top: 6px; }
		.imf-toc { background: var(--subtle-fg); border-radius: var(--border-radius-md); padding: 10px 14px; margin: 12px 0; line-height: 1.9; }
		.imf-toc b { margin-right: 8px; }
		.imf-steps { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin: 8px 0 12px; }
		.imf-step { padding: 3px 10px; border-radius: 999px; font-size: var(--text-sm); font-weight: 600; }
		.imf-step.gray { background: var(--gray-100); color: var(--gray-700); }
		.imf-step.orange { background: var(--orange-100); color: var(--orange-700); }
		.imf-step.blue { background: var(--blue-100); color: var(--blue-700); }
		.imf-step.purple { background: var(--purple-100); color: var(--purple-700); }
		.imf-step.green { background: var(--green-100); color: var(--green-700); }
		.imf-arrow { color: var(--text-muted); }
		.imf-req { font-size: var(--text-xs); font-weight: 500; color: var(--red-600); margin-left: 4px; }
		.imf-step.red { background: var(--red-100); color: var(--red-700); }
		/* Fluent 2 pieces: the flow as numbered cards, the tabs and levels as small cards, FAQ as collapsibles */
		.imf-fx-flow { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin: 16px 0 10px; }
		.imf-fx-card { position: relative; padding: 14px 14px 12px; border: 1px solid var(--border-color); border-radius: 8px; background: var(--fg-color); box-shadow: 0 1px 2px rgba(0, 0, 0, 0.06); }
		.imf-fx-card b { display: block; font-size: var(--text-md); }
		.imf-fx-card p { margin: 6px 0 0; font-size: var(--text-sm); color: var(--text-muted); line-height: 1.45; }
		.imf-fx-num { display: inline-flex; align-items: center; justify-content: center; width: 24px; height: 24px; margin-bottom: 8px; border-radius: 50%; background: var(--at-sidebar-active-bg); color: var(--at-sidebar-active-text); font-size: var(--text-sm); font-weight: 600; }
		.imf-fx-who { position: absolute; top: 14px; right: 14px; padding: 1px 8px; border-radius: 999px; background: var(--subtle-fg); font-size: var(--text-xs); color: var(--text-muted); }
		.imf-fx-tabstrip { display: flex; flex-wrap: wrap; gap: 0; margin: 8px 0 16px; border-bottom: 1px solid var(--border-color); }
		.imf-fx-tabstrip a { padding: 8px 8px; border-bottom: 2px solid transparent; color: var(--text-color); white-space: nowrap; text-decoration: none; }
		.imf-fx-tabstrip a:hover { border-bottom-color: var(--at-sidebar-active-text, var(--primary)); color: var(--at-sidebar-active-text, var(--primary)); background: var(--at-sidebar-active-bg, var(--subtle-fg)); border-radius: 6px 6px 0 0; }
		.imf-fx-opt { margin-left: 4px; font-size: var(--text-xs); color: var(--text-muted); }
		.imf-fx-status th { width: 1%; white-space: nowrap; }
		.imf-fx-tabs .imf-step { align-self: flex-start; margin-bottom: 4px; }
		.imf-fx-or { color: var(--text-muted); margin: 0 4px 0 8px; font-size: var(--text-sm); }
		.imf-fx-list { margin: 8px 0 12px; padding-left: 20px; }
		.imf-fx-list li { margin-bottom: 4px; }
		.imf-fx-tabs, .imf-fx-levels { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; margin: 12px 0; }
		.imf-fx-tabs > div, .imf-fx-levels > div { display: flex; flex-direction: column; gap: 2px; padding: 12px 14px; border-radius: 8px; background: var(--subtle-fg); }
		.imf-fx-tabs span, .imf-fx-levels span { font-size: var(--text-sm); color: var(--text-muted); line-height: 1.45; }
		.imf-fx-levels > div { border-left: 3px solid var(--at-sidebar-active-bar); }
		.imf-fx-levels .imf-fx-amt { font-weight: 600; color: var(--text-color); }
		.imf-fx-compact th, .imf-fx-compact td { padding: 6px 12px; }
		.imf-fx-hint { margin-left: 8px; padding: 1px 8px; border-radius: 999px; background: var(--subtle-fg); font-size: var(--text-xs); color: var(--text-muted); white-space: nowrap; }
		.imf-fx-faq { border: 1px solid var(--border-color); border-radius: 8px; margin-bottom: 8px; background: var(--fg-color); }
		.imf-fx-faq summary { padding: 10px 14px; font-weight: 600; cursor: pointer; }
		.imf-fx-faq summary::marker { color: var(--at-sidebar-active-bar); }
		.imf-fx-faq p { margin: 0; padding: 0 14px 12px; color: var(--text-muted); }
		@media (max-width: 991px) { .imf-fx-flow { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
		@media (max-width: 767px) { .imf-guide { flex-direction: column; } .imf-guide-nav { position: static; flex: none; width: 100%; } .imf-fx-tabs, .imf-fx-levels { grid-template-columns: 1fr; } }
	</style>`).appendTo(document.head);
}
