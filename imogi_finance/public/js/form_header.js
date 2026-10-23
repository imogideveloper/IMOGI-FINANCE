// Record header for doctypes with an image field (like SAP Fiori's object page / Dynamics 365's
// entity image): above the tabs, on every tab, the image (click to upload / change, as in Frappe's
// sidebar), the title, the ID and a few key fields, read only.
// Key fields per doctype, set from the doctype's form script:
//   imogi_finance.form_header_fields["Item"] = [
//       "item_group",                                   a fieldname, shown formatted
//       { label: "Status", value: (doc) => html },      or a computed value
//   ];
// Without it the first four "In List View" fields are shown.
(() => {
	const { Sidebar } = frappe.ui.form;
	if (!Sidebar || Sidebar.prototype._imf_header) return;
	Sidebar.prototype._imf_header = true;
	frappe.provide("imogi_finance.form_header_fields");

	const MAX_DEFAULT_FIELDS = 4;
	const SKIP_FIELDTYPES = [
		"Attach Image",
		"Code",
		"HTML",
		"Long Text",
		"Small Text",
		"Table",
		"Table MultiSelect",
		"Text",
		"Text Editor",
	];

	const make = Sidebar.prototype.make;
	Sidebar.prototype.make = function () {
		make.call(this);
		if (!this.frm.meta.image_field) return;

		// Frappe makes a new sidebar on every render of the form (reload, back from a linked form):
		// drop the previous one's header, or they pile up above the tabs
		this.frm.layout.wrapper.find(".at-form-header").remove();
		this.at_header = $(`<div class="at-form-header">
			<div class="at-form-header-image form-sidebar"></div>
			<div class="at-form-header-body">
				<div class="at-form-header-title"></div>
				<div class="at-form-header-id"></div>
				<div class="at-form-header-fields"></div>
			</div>
		</div>`);
		this.at_header.find(".at-form-header-image").append(this.image_section);
		// Frappe puts Like / Print beside the image when there is one: they stay in the info panel
		this.sidebar
			.find(".sidebar-meta-details > .flex")
			.first()
			.append(this.image_section.find(".form-stats-likes"));

		// field edits show before saving
		$(this.frm.wrapper)
			.off("dirty.at_form_header")
			.on("dirty.at_form_header", () => this.at_render_header());
		this.at_render_header();
	};

	const refresh = Sidebar.prototype.refresh;
	Sidebar.prototype.refresh = function () {
		refresh.call(this);
		this.at_render_header();
	};

	Sidebar.prototype.at_render_header = function () {
		const $header = this.at_header;
		if (!$header) return;
		if (this.frm.is_new()) {
			$header.detach();
			return;
		}

		// the first page holds the tabs; later pages come from page breaks
		const $page = this.frm.layout.wrapper.children(".form-page").first();
		if (!$header.parent().is($page)) $header.prependTo($page);

		const doc = this.frm.doc;
		const title = frappe.utils.html2text(this.frm.get_title() || doc.name);
		$header.find(".at-form-header-title").text(title);
		$header
			.find(".at-form-header-id")
			.text(doc.name)
			.toggle(title !== doc.name);

		const spec = imogi_finance.form_header_fields[this.frm.doctype] || get_default_fields(this.frm);
		$header.find(".at-form-header-fields").html(
			spec
				.map((field) => render_field(this.frm, field))
				.filter(Boolean)
				.join("")
		);
	};

	function get_default_fields(frm) {
		const skip = [frm.meta.title_field, frm.meta.image_field];
		return frm.meta.fields
			.filter(
				(df) =>
					df.in_list_view &&
					!df.hidden &&
					!skip.includes(df.fieldname) &&
					!SKIP_FIELDTYPES.includes(df.fieldtype) &&
					!frappe.model.no_value_type.includes(df.fieldtype)
			)
			.slice(0, MAX_DEFAULT_FIELDS)
			.map((df) => df.fieldname);
	}

	function render_field(frm, field) {
		const doc = frm.doc;
		let label, html;
		if (typeof field === "string") {
			const df = frappe.meta.get_docfield(frm.doctype, field, doc.name);
			if (!df) return "";
			label = __(df.label, null, frm.doctype);
			const value = doc[field];
			html = [undefined, null, ""].includes(value)
				? ""
				: frappe.format(value, df, { no_icon: true, inline: true }, doc);
		} else {
			label = __(field.label);
			html = field.value(doc);
		}
		return `<div class="at-form-header-field">
			<div class="at-form-header-label">${frappe.utils.escape_html(label)}</div>
			<div class="at-form-header-value">${html || '<span class="text-muted">-</span>'}</div>
		</div>`;
	}
})();
