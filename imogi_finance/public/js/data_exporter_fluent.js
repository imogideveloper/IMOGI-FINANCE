// Export Data dialog (list > Export, Data Import > template), laid out after Microsoft Fluent: a wider dialog,
// the file type as a segmented control, what to export as option cards with their record counts, the fields
// grouped by the doctype's sections / child tables (collapsible, counted, a group checkbox each), a search, and a
// footer with what will be exported. Only the dialog is new: the fields offered, the filters and the export
// itself (frappe.core...download_template, same arguments) are Frappe's (DataExporter, extended here).
//
// Frappe loads its DataExporter lazily (data_import_tools.bundle.js); the class is extended as it is assigned.
(() => {
	frappe.provide("frappe.data_import");
	if (frappe.data_import._at_fluent_exporter) return;
	frappe.data_import._at_fluent_exporter = true;

	const install = (Base) => make_fluent_exporter(Base);
	if (frappe.data_import.DataExporter) {
		frappe.data_import.DataExporter = install(frappe.data_import.DataExporter);
	} else {
		Object.defineProperty(frappe.data_import, "DataExporter", {
			configurable: true,
			get: () => undefined,
			set(cls) {
				Object.defineProperty(frappe.data_import, "DataExporter", {
					value: install(cls),
					writable: true,
					configurable: true,
				});
			},
		});
	}

	const SCOPES = [
		{ value: "all", label: __("All records"), hint: null },
		{ value: "by_filter", label: __("Filtered records"), hint: __("Records matching the filters below") },
		{ value: "5_records", label: __("First 5 records"), hint: __("A quick sample") },
		{ value: "blank_template", label: __("Blank template"), hint: __("Headers only, to fill and import") },
	];

	function make_fluent_exporter(Base) {
		return class FluentDataExporter extends Base {
			make_dialog(filetype = "CSV") {
				this.file_type = filetype;
				this.scope = this.exporting_for === "Insert New Records" ? "blank_template" : "all";
				this.counts = { blank_template: 0, "5_records": 5 };
				this.groups = this.build_groups();

				this.dialog = new frappe.ui.Dialog({
					title: __("Export Data"),
					size: "large",
					fields: [
						// kept for callers that drive the dialog (list > Export sets "by_filter")
						{ fieldtype: "Data", fieldname: "file_type", hidden: 1, default: this.file_type },
						{ fieldtype: "Data", fieldname: "export_records", hidden: 1, default: this.scope },
						{ fieldtype: "HTML", fieldname: "fluent" },
						{ fieldtype: "HTML", fieldname: "filter_area" },
					],
					primary_action_label: __("Export"),
					primary_action: () => this.export_records(),
					secondary_action_label: __("Cancel"),
					secondary_action: () => this.dialog.hide(),
				});
				this.dialog.$wrapper.addClass("at-export-dialog");

				// set_value("export_records" / "file_type") from callers updates the cards
				const set_value = this.dialog.set_value.bind(this.dialog);
				this.dialog.set_value = (fieldname, value) => {
					const result = set_value(fieldname, value);
					if (fieldname === "export_records") this.set_scope(value);
					if (fieldname === "file_type") this.set_file_type(value);
					return result;
				};

				this.render();
				this.make_filter_area();
				this.select_mandatory();
				this.refresh_counts();
				this.dialog.show();
			}

			// ---- data ----------------------------------------------------------------------------------

			// [{ key: doctype | child table fieldname, title, child: bool, required: bool, fields: [option] }]:
			// the parent's fields by section (in form order), then one group per child table
			build_groups() {
				const options = (key, child_fieldname) =>
					this.get_multicheck_options(child_fieldname ? key : this.doctype, child_fieldname);
				const parent_options = options(this.doctype);
				const section_of = {};
				let section = __("Details");
				let tab = null;
				for (const df of frappe.meta.get_docfields(this.doctype)) {
					if (df.fieldtype === "Tab Break") {
						tab = df.label ? __(df.label, null, df.parent) : null;
						section = tab || section;
					} else if (df.fieldtype === "Section Break") {
						section = df.label ? __(df.label, null, df.parent) : tab || section;
					} else {
						section_of[df.fieldname] = section;
					}
				}
				const groups = [];
				const by_title = {};
				// the ID goes with the first section
				const first = parent_options.find((o) => o.value !== "name" && section_of[o.value]);
				section_of.name = first ? section_of[first.value] : __("Details");
				for (const option of parent_options) {
					const title = section_of[option.value] || __("Details");
					if (!by_title[title]) {
						by_title[title] = { key: this.doctype, title, child: false, fields: [] };
						groups.push(by_title[title]);
					}
					by_title[title].fields.push(option);
				}
				for (const df of frappe.meta.get_table_fields(this.doctype)) {
					groups.push({
						key: df.fieldname,
						title: __(df.label || df.fieldname, null, df.parent),
						subtitle: __(df.options),
						child: true,
						required: !!df.reqd,
						fields: options(df.options, df.fieldname),
					});
				}
				groups.forEach((group, i) => (group.id = `g${i}`));
				this.selected = {};
				for (const group of groups) this.selected[group.key] ||= new Set();
				return groups;
			}

			all_options() {
				return this.groups.flatMap((group) => group.fields.map((option) => [group, option]));
			}

			// ---- layout --------------------------------------------------------------------------------

			render() {
				const $body = this.dialog.get_field("fluent").$wrapper;
				const esc = frappe.utils.escape_html;
				$body.html(`
					<div class="at-export">
						<div class="at-export-sub">${esc(__(this.doctype))}</div>

						<div class="at-export-row">
							<div class="at-export-label">${__("Format")}</div>
							<div class="at-export-seg" role="radiogroup">
								${["CSV", "Excel"].map((t) => `<button type="button" role="radio" data-file-type="${t}">${t}</button>`).join("")}
							</div>
						</div>

						<div class="at-export-label">${__("What to export")}</div>
						<div class="at-export-cards" role="radiogroup">
							${SCOPES.map(
								(s) => `<button type="button" role="radio" class="at-export-card" data-scope="${s.value}">
									<span class="at-export-radio"></span>
									<span class="at-export-card-text">
										<span class="at-export-card-title">${s.label}</span>
										<span class="at-export-card-hint" data-hint="${s.value}">${s.hint || ""}</span>
									</span>
								</button>`
							).join("")}
						</div>
						<div class="at-export-filters"></div>

						<div class="at-export-fields-head">
							<div>
								<span class="at-export-label">${__("Fields")}</span>
								<span class="at-export-counter"></span>
							</div>
							<div class="at-export-quick">
								<a data-select="all">${__("All")}</a> ·
								<a data-select="required">${__("Required only")}</a> ·
								<a data-select="none">${__("None")}</a>
							</div>
						</div>
						<div class="at-export-search">
							${frappe.utils.icon("search", "sm")}
							<input type="search" placeholder="${__("Search fields")}" aria-label="${__("Search fields")}">
						</div>
						<div class="at-export-groups">
							${this.groups.map((group, i) => this.group_html(group, i === 0)).join("")}
						</div>
						<div class="at-export-empty hide">${__("No field matches the search")}</div>
					</div>`);

				// the filter area (Frappe's FilterGroup) under the cards
				$body.find(".at-export-filters").append(this.dialog.get_field("filter_area").$wrapper);

				$body.on("click", "[data-file-type]", (e) => this.set_file_type(e.currentTarget.dataset.fileType));
				$body.on("click", "[data-scope]", (e) => this.set_scope(e.currentTarget.dataset.scope));
				$body.on("click", "[data-select]", (e) => {
					e.preventDefault();
					const how = e.currentTarget.dataset.select;
					if (how === "all") this.select_all();
					else if (how === "required") this.select_mandatory();
					else this.unselect_all();
				});
				$body.on("click", ".at-export-group-toggle", (e) =>
					$(e.currentTarget).closest(".at-export-group").toggleClass("open")
				);
				$body.on("keydown", ".at-export-group-toggle", (e) => {
					if (e.key !== "Enter" && e.key !== " ") return;
					e.preventDefault();
					$(e.currentTarget).closest(".at-export-group").toggleClass("open");
				});
				$body.on("change", ".at-export-group-check", (e) => {
					const group = this.groups.find((g) => g.id === e.currentTarget.dataset.group);
					const visible = this.visible_options(group);
					for (const option of visible) this.toggle(group.key, option.value, e.currentTarget.checked);
					this.sync();
				});
				$body.on("change", ".at-export-field input", (e) => {
					const { key, value } = e.currentTarget.dataset;
					this.toggle(key, value, e.currentTarget.checked);
					this.sync();
				});
				$body.on("input", ".at-export-search input", (e) => this.search(e.currentTarget.value));

				this.$body = $body;
				this.set_file_type(this.file_type);
				this.set_scope(this.scope);
				this.dialog.$wrapper.find(".modal-footer").prepend('<div class="at-export-summary"></div>');
			}

			group_html(group, open) {
				const esc = frappe.utils.escape_html;
				return `<div class="at-export-group ${open ? "open" : ""}" data-group="${group.id}">
					<div class="at-export-group-head">
						<div role="button" tabindex="0" class="at-export-group-toggle" aria-label="${__("Show or hide")}">
							${frappe.utils.icon("right", "xs")}
							<span class="at-export-group-title">${esc(group.title)}</span>
							${group.child ? `<span class="at-export-tag">${__("Child table")}${group.required ? " · " + __("1 row required") : ""}</span>` : ""}
							<span class="at-export-group-count"></span>
						</div>
						<input type="checkbox" class="at-export-group-check" data-group="${group.id}" aria-label="${__("Select group")}">
					</div>
					<div class="at-export-group-body">
						${group.fields
							.map(
								(option) => `<label class="at-export-field" data-label="${esc(option.label.toLowerCase())} ${option.value}">
									<input type="checkbox" data-key="${group.key}" data-value="${option.value}">
									<span class="at-export-field-label" title="${esc(option.value)}">${esc(option.label)}</span>
									${option.danger ? `<span class="at-export-req" title="${__("Required")}"></span>` : ""}
								</label>`
							)
							.join("")}
					</div>
				</div>`;
			}

			// ---- state ---------------------------------------------------------------------------------

			set_file_type(type) {
				this.file_type = type === "Excel" ? "Excel" : "CSV";
				this.$body?.find("[data-file-type]").each((i, el) => {
					const on = el.dataset.fileType === this.file_type;
					el.classList.toggle("active", on);
					el.setAttribute("aria-checked", on);
				});
				this.sync();
			}

			set_scope(scope) {
				if (!SCOPES.some((s) => s.value === scope)) return;
				this.scope = scope;
				this.$body?.find("[data-scope]").each((i, el) => {
					const on = el.dataset.scope === scope;
					el.classList.toggle("active", on);
					el.setAttribute("aria-checked", on);
				});
				this.$body?.find(".at-export-filters").toggleClass("hide", scope !== "by_filter");
				if (scope === "by_filter") this.refresh_counts();
				this.sync();
			}

			toggle(key, value, on) {
				const set = (this.selected[key] ||= new Set());
				on ? set.add(value) : set.delete(value);
			}

			visible_options(group) {
				const $group = this.$body.find(`.at-export-group[data-group="${group.id}"]`);
				return group.fields.filter((option) => {
					const el = $group.find(`input[data-value="${CSS.escape(option.value)}"]`).closest(".at-export-field").get(0);
					return el && !el.classList.contains("hide");
				});
			}

			// checkboxes, group checks / counts, the counter, the summary and the Export button from the state
			sync() {
				if (!this.$body) return;
				let total = 0;
				let chosen = 0;
				for (const group of this.groups) {
					const set = this.selected[group.key];
					const $group = this.$body.find(`.at-export-group[data-group="${group.id}"]`);
					let n = 0;
					for (const option of group.fields) {
						const on = set.has(option.value);
						$group.find(`input[data-value="${CSS.escape(option.value)}"]`).prop("checked", on);
						n += on ? 1 : 0;
					}
					total += group.fields.length;
					chosen += n;
					$group.find(".at-export-group-count").text(`${n}/${group.fields.length}`);
					$group.toggleClass("has-selection", n > 0);
					const check = $group.find(".at-export-group-check").get(0);
					check.checked = n === group.fields.length;
					check.indeterminate = n > 0 && n < group.fields.length;
				}
				this.$body
					.find(".at-export-counter")
					.html(__("{0} of {1} selected", [`<b>${chosen}</b>`, total]));

				const parent_chosen = this.groups.filter((g) => !g.child).some((g) => this.selected[g.key].size);
				const count = this.counts[this.scope];
				const scope_label = SCOPES.find((s) => s.value === this.scope).label;
				this.dialog.$wrapper
					.find(".at-export-summary")
					.text([this.file_type, scope_label, __("{0} fields", [chosen])].join(" · "));
				const $primary = this.dialog.get_primary_btn();
				$primary.prop("disabled", !parent_chosen);
				$primary.text(
					count == null || count === 0 || this.scope === "blank_template"
						? __("Export")
						: count === 1
						? __("Export 1 record")
						: __("Export {0} records", [count])
				);
			}

			refresh_counts() {
				frappe.db.count(this.doctype).then((n) => {
					this.counts.all = n;
					this.set_hint("all", n === 1 ? __("1 record") : __("{0} records", [n]));
					this.sync();
				});
				if (this.filter_group) {
					frappe.db.count(this.doctype, { filters: this.get_filters() }).then((n) => {
						this.counts.by_filter = n;
						this.set_hint("by_filter", n === 1 ? __("1 record matches") : __("{0} records match", [n]));
						this.sync();
					});
				}
			}

			set_hint(scope, text) {
				this.$body?.find(`[data-hint="${scope}"]`).text(text);
			}

			search(text) {
				const q = (text || "").trim().toLowerCase();
				let any = false;
				this.$body.find(".at-export-group").each((i, group) => {
					let matches = 0;
					$(group)
						.find(".at-export-field")
						.each((j, field) => {
							const hit = !q || field.dataset.label.includes(q);
							field.classList.toggle("hide", !hit);
							matches += hit ? 1 : 0;
						});
					group.classList.toggle("hide", !matches);
					if (q && matches) group.classList.add("open");
					any ||= matches > 0;
				});
				this.$body.find(".at-export-empty").toggleClass("hide", any);
			}

			// ---- Frappe's DataExporter API, on the new state -------------------------------------------

			update_record_count_message() {
				this.refresh_counts();
			}

			update_primary_action() {
				this.sync();
			}

			setup_search_input() {}

			setup_on_page_show() {}

			make_select_all_buttons() {}

			select_all() {
				for (const [group, option] of this.all_options()) this.selected[group.key].add(option.value);
				this.sync();
			}

			unselect_all() {
				for (const group of this.groups) this.selected[group.key].clear();
				// updating existing records needs the ID
				if (this.exporting_for === "Update Existing Records") {
					for (const group of this.groups) if (group.fields.some((o) => o.value === "name")) this.selected[group.key].add("name");
				}
				this.sync();
			}

			// required fields of the parent and of the child tables with a required row (as Frappe's)
			select_mandatory() {
				for (const group of this.groups) this.selected[group.key].clear();
				for (const group of this.groups) {
					if (group.child && !group.required) continue;
					for (const option of group.fields) if (option.danger) this.selected[group.key].add(option.value);
				}
				this.sync();
			}

			make_filter_area() {
				super.make_filter_area();
				// FilterGroup's on_change calls update_record_count_message -> refresh_counts; filters added by code
				// (list > Export of the selected rows) do not, so count after them too
				const add = this.filter_group.add_filters_to_filter_group.bind(this.filter_group);
				this.filter_group.add_filters_to_filter_group = (filters) => {
					const result = add(filters);
					Promise.resolve(result).then(() => setTimeout(() => this.refresh_counts(), 100));
					return result;
				};
			}

			export_records() {
				const export_fields = {};
				const keys = [...new Set(this.groups.map((g) => g.key))];
				for (const key of keys) {
					// in the order the fields are offered, as Frappe's MultiCheck gives them
					export_fields[key] = this.groups
						.filter((g) => g.key === key)
						.flatMap((g) => g.fields.map((o) => o.value))
						.filter((value) => this.selected[key].has(value));
				}
				open_url_post("/api/method/frappe.core.doctype.data_import.data_import.download_template", {
					doctype: this.doctype,
					file_type: this.file_type,
					export_records: this.scope,
					export_fields,
					export_filters: this.scope === "by_filter" ? this.get_filters() : null,
				});
			}
		};
	}
})();
