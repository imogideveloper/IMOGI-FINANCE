// Replace each list view's per-field standard filters with ONE search bar that matches the typed text
// across all of that doctype's own fields (OR across text/number/date columns + name). The "Filter",
// sort and saved-filter controls stay for power users; only the row of per-field filter boxes is hidden.
//
// Typing also offers up to eight matching records in a dropdown: picking one opens it, which saves
// filtering the list and then hunting for the row. Arrows move, Enter opens the highlighted one,
// Enter on nothing just filters the list as before, Escape closes.
(() => {
	const ListView = frappe.views.ListView;
	if (!ListView || ListView.prototype._imf_search_bar) return;
	ListView.prototype._imf_search_bar = true;

	const STYLE_ID = "imf-search-bar-style";
	const SUGGESTION_LIMIT = 8;

	// field types worth matching with LIKE; layout/table/editor/binary types are left out
	const ALLOWED = new Set([
		"Data", "Link", "Dynamic Link", "Select", "Small Text", "Text", "Long Text",
		"Read Only", "Code", "Phone", "Autocomplete", "Int", "Float", "Currency",
		"Percent", "Date", "Datetime", "Time", "Rating",
	]);

	function inject_style() {
		if (document.getElementById(STYLE_ID)) return;
		const style = document.createElement("style");
		style.id = STYLE_ID;
		style.textContent = `
			/* Frappe pushes the controls beside this box downward: .filter-section carries
			   margin-top: 3px and every .btn-group inside it margin: var(--margin-xs) (5px).
			   A bare input carries neither, so the search box floated ~8px above them.
			   Drop the odd 3px, then give the box the same 5px rhythm and the button's own
			   height, so the three line up by construction rather than by eyeballing. */
			.page-form { align-items: center; }
			.page-form .filter-section { margin-top: 0; }

			/* The per-field filter row is replaced by this box, and a style rule is what replaces it.
			   Hiding it from JavaScript was a race nobody could win: FilterArea.make_standard_filters
			   is **async**, so on a doctype whose meta takes a moment -- most of HR, Payroll Entry among
			   them -- the row was built after the code that hid it had already run, and came back. A rule
			   does not care when the row appears. The "Filter" button, the sort control and Saved Filters
			   live outside this section and are untouched, so advanced filtering is all still there. */
			.page-form .standard-filter-section { display: none !important; }
			.mobile-id-filter { display: none !important; }

			.imf-search-wrap {
				position: relative;
				display: flex; align-items: center;
				flex: 1 1 320px; max-width: 520px;
				margin: var(--margin-xs, 5px) 8px var(--margin-xs, 5px) 0;
			}
			.imf-search-wrap .imf-search-input {
				height: var(--btn-height, 28px);
				margin-bottom: 0;
			}

			.imf-sugg {
				position: absolute; top: calc(100% + 4px); left: 0; right: 0; z-index: 1001;
				background: var(--fg-color);
				border: 1px solid var(--border-color);
				border-radius: var(--border-radius-md, 6px);
				box-shadow: var(--shadow-md, 0 4px 16px rgba(0,0,0,.12));
				max-height: 320px; overflow-y: auto; overflow-x: hidden;
			}
			.imf-sugg-item {
				display: flex; align-items: baseline; justify-content: space-between; gap: 12px;
				padding: 7px 12px; cursor: pointer; font-size: 13px;
			}
			.imf-sugg-item + .imf-sugg-item { border-top: 1px solid var(--border-color); }
			.imf-sugg-item.is-active, .imf-sugg-item:hover { background: var(--control-bg); }
			.imf-sugg-title {
				color: var(--text-color); min-width: 0;
				overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
			}
			.imf-sugg-name { color: var(--text-muted); font-size: 11px; white-space: nowrap; }
			.imf-sugg-note {
				padding: 8px 12px; color: var(--text-muted); font-size: 12px;
			}
			.imf-sugg-foot {
				padding: 6px 12px; border-top: 1px solid var(--border-color);
				color: var(--text-muted); font-size: 11px;
			}
		`;
		document.head.appendChild(style);
	}

	function searchable_fields(meta) {
		const names = (meta.fields || [])
			.filter((f) => ALLOWED.has(f.fieldtype) && !f.is_virtual && f.fieldname)
			.map((f) => f.fieldname);
		names.push("name");
		return Array.from(new Set(names));
	}

	// The per-field row, watched for rather than hidden once.
	//
	// Three things defeated the simpler attempts. FilterArea.make_standard_filters is **async**, so
	// hiding the row when the view is set up runs too early. The row is built again for every route, so
	// hiding it once is not enough. And a stylesheet rule -- the obvious answer -- only reaches a
	// browser that re-fetches the stylesheet, which nginx's year-long cache on /assets made rare: that
	// is what produced the "muncul, hilang, muncul" pattern, the rule being right and simply absent.
	//
	// So the DOM is watched instead, from a script whose url carries a cache stamp and therefore always
	// arrives. Whenever a section appears it is hidden on the spot, with `important` so nothing set
	// inline can outrank it. The observer only works when a mutation actually carries one of these
	// sections, so an idle desk pays nothing for it.
	function watch_standard_filters() {
		if (window._imf_filter_watch) return;
		window._imf_filter_watch = true;
		const SEL = ".standard-filter-section, .mobile-id-filter";

		const hide = () => {
			document.querySelectorAll(SEL).forEach((el) => {
				if (el.style.getPropertyValue("display") !== "none") {
					el.style.setProperty("display", "none", "important");
				}
			});
		};

		hide();
		new MutationObserver((mutations) => {
			for (const mutation of mutations) {
				for (const node of mutation.addedNodes) {
					if (node.nodeType === 1 && (node.matches?.(SEL) || node.querySelector?.(SEL))) {
						hide();
						return;
					}
				}
			}
		}).observe(document.body, { childList: true, subtree: true });
	}

	function hide_standard_filters(me) {
		const pf = me.page && me.page.page_form;
		if (pf) pf.find(".standard-filter-section").hide();
	}

	ListView.prototype._imf_setup_search_bar = function () {
		const me = this;
		watch_standard_filters();
		hide_standard_filters(me);
		if (me._imf_search_ready) return;
		const pf = me.page && me.page.page_form;
		if (!pf || !pf.length) return;
		me._imf_search_ready = true;
		inject_style();

		const meta = me.meta || frappe.get_meta(me.doctype) || { fields: [] };
		me._imf_search_fields = searchable_fields(meta);
		me._imf_title_field = meta.title_field && meta.title_field !== "name" ? meta.title_field : null;

		// the controls next to it are buttons; centring the row is what lines them up
		pf.css("align-items", "center");

		const label = __("Search {0}", [__(me.doctype)]);
		const $wrap = $(
			'<div class="imf-search-wrap">' +
				'<input type="text" class="form-control input-sm imf-search-input" autocomplete="off" ' +
				'placeholder="\u{1F50D} ' + frappe.utils.escape_html(label) + '…">' +
				'<div class="imf-sugg" style="display:none"></div>' +
			"</div>"
		);
		pf.prepend($wrap);

		const $input = $wrap.find("input");
		const $sugg = $wrap.find(".imf-sugg");
		me._imf_sugg_rows = [];
		me._imf_sugg_active = -1;

		const close = () => {
			$sugg.hide().empty();
			me._imf_sugg_rows = [];
			me._imf_sugg_active = -1;
		};

		const open_active = () => {
			const row = me._imf_sugg_rows[me._imf_sugg_active];
			if (!row) return false;
			close();
			frappe.set_route(["Form", me.doctype, row.name]);
			return true;
		};

		const paint = () => {
			$sugg.find(".imf-sugg-item").each((i, el) => {
				$(el).toggleClass("is-active", i === me._imf_sugg_active);
			});
		};

		const render = (rows, term) => {
			me._imf_sugg_rows = rows;
			me._imf_sugg_active = -1;
			if (!rows.length) {
				$sugg.html(`<div class="imf-sugg-note">${__("Tidak ada yang cocok dengan “{0}”", [frappe.utils.escape_html(term)])}</div>`).show();
				return;
			}
			const items = rows
				.map((row) => {
					const title = me._imf_title_field ? row[me._imf_title_field] || row.name : row.name;
					const showName = title !== row.name;
					return `<div class="imf-sugg-item">
							<span class="imf-sugg-title">${frappe.utils.escape_html(String(title))}</span>
							${showName ? `<span class="imf-sugg-name">${frappe.utils.escape_html(row.name)}</span>` : ""}
						</div>`;
				})
				.join("");
			$sugg
				.html(items + `<div class="imf-sugg-foot">${__("Enter untuk menyaring daftar")}</div>`)
				.show();
		};

		const fetch_suggestions = (term) => {
			if (!term || term.length < 2) return close();
			const like = "%" + term + "%";
			const fields = ["name"];
			if (me._imf_title_field) fields.push(me._imf_title_field);

			frappe
				.call({
					method: "frappe.client.get_list",
					args: {
						doctype: me.doctype,
						fields,
						or_filters: me._imf_search_fields.map((f) => [me.doctype, f, "like", like]),
						limit_page_length: SUGGESTION_LIMIT,
					},
					// a suggestion list must never freeze the page or shout on failure
					freeze: false,
				})
				.then((r) => {
					// a slower reply for an older term must not overwrite a newer one
					if (($input.val() || "").trim() !== term) return;
					render(r && r.message ? r.message : [], term);
				})
				.catch(() => close());
		};

		const apply_filter = () => {
			me._imf_search_term = ($input.val() || "").trim();
			me.start = 0;
			me.refresh();
		};

		const on_type = () => {
			const term = ($input.val() || "").trim();
			fetch_suggestions(term);
			apply_filter();
		};
		const debounced = frappe.utils.debounce ? frappe.utils.debounce(on_type, 300) : on_type;

		$input.on("input", debounced);
		$input.on("focus", function () {
			const term = ($input.val() || "").trim();
			if (term.length >= 2 && me._imf_sugg_rows.length) $sugg.show();
		});

		$input.on("keydown", function (e) {
			const count = me._imf_sugg_rows.length;
			if (e.key === "ArrowDown" && count) {
				e.preventDefault();
				me._imf_sugg_active = (me._imf_sugg_active + 1) % count;
				paint();
			} else if (e.key === "ArrowUp" && count) {
				e.preventDefault();
				me._imf_sugg_active = (me._imf_sugg_active - 1 + count) % count;
				paint();
			} else if (e.key === "Enter") {
				e.preventDefault();
				if (!open_active()) {
					close();
					apply_filter();
				}
			} else if (e.key === "Escape") {
				close();
			}
		});

		$sugg.on("click", ".imf-sugg-item", function () {
			me._imf_sugg_active = $(this).index();
			open_active();
		});

		$(document).on("click.imf_sugg", (e) => {
			if (!$wrap[0].contains(e.target)) close();
		});
	};

	// inject once the view is set up
	const setup_view = ListView.prototype.setup_view;
	ListView.prototype.setup_view = function () {
		const r = setup_view ? setup_view.apply(this, arguments) : undefined;
		try { this._imf_setup_search_bar(); } catch (e) { /* no-op */ }
		return r;
	};

	// keep the per-field filters hidden across refreshes, and make sure the bar exists
	const before_refresh = ListView.prototype.before_refresh;
	ListView.prototype.before_refresh = function () {
		try { this._imf_setup_search_bar(); } catch (e) { /* no-op */ }
		return before_refresh ? before_refresh.apply(this, arguments) : Promise.resolve();
	};

	// add the OR search across the doctype's fields to the server args
	const get_args = ListView.prototype.get_args;
	ListView.prototype.get_args = function () {
		const args = get_args.apply(this, arguments);
		const term = this._imf_search_term;
		if (term && this._imf_search_fields && this._imf_search_fields.length) {
			const like = "%" + term + "%";
			args.or_filters = this._imf_search_fields.map((f) => [this.doctype, f, "like", like]);
		}
		return args;
	};
})();
