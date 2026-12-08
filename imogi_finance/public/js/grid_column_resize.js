// Copyright (c) 2026, Imogi and contributors
//
// Frappe's own "Edit Columns" dialog (the gear icon on a grid) only offers 12 discrete
// presets (60px up to 600px, picked by typing a 1-12 "Columns" number) - no free dragging.
// Each column cell is a `.col[data-fieldname]` div, present once in the heading row and
// once per data row, all sized by the same `.col-xs-N` class (flex: 1 0 Npx under the
// hood - see erpnext/public/js/frappe/form/grid_row.js's col_sizes table). An inline style
// on a specific cell beats that class with no !important needed, so dragging just sets
// flex/width directly on every cell sharing a fieldname.
//
// GridRow/Grid aren't reachable as a global (they're bundled ES modules, not assigned to
// frappe.ui.form.*), so this works from the rendered DOM instead of patching a class:
// a MutationObserver re-scans whenever grid rows are added (paging, "Add Row", a fresh
// form) to attach a handle to each heading cell and re-apply any stored width.
//
// Widths are kept in localStorage by column fieldname alone (not per doctype+grid) - a
// deliberate simplification: resizing "Item Code" once-sizes it everywhere, which matches
// how these are used far more often than it collides.

frappe.provide("imogi_finance.grid_column_resize");

(() => {
	const STORAGE_KEY = "imf_grid_column_widths";
	const MIN_WIDTH = 50;

	function load_widths() {
		try {
			return JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}");
		} catch (error) {
			return {};
		}
	}

	function save_width(fieldname, px) {
		const widths = load_widths();
		widths[fieldname] = px;
		try {
			localStorage.setItem(STORAGE_KEY, JSON.stringify(widths));
		} catch (error) {
			// storage full or unavailable - the resize still works for this page view
		}
	}

	function apply_width($col, px) {
		$col.css({ flex: `0 0 ${px}px`, width: `${px}px`, "max-width": "none" });
	}

	function apply_stored_widths(root) {
		const widths = load_widths();
		if (!Object.keys(widths).length) return;
		$(root)
			.find(".col[data-fieldname]")
			.each(function () {
				const $col = $(this);
				const fieldname = $col.attr("data-fieldname");
				if (widths[fieldname]) apply_width($col, widths[fieldname]);
			});
	}

	function bind_handle($header_col) {
		if ($header_col.find(".imf-col-resize-handle").length) return;
		const fieldname = $header_col.attr("data-fieldname");
		if (!fieldname) return;

		const $handle = $('<span class="imf-col-resize-handle"></span>');
		$header_col.css("position", "relative").append($handle);

		$handle.on("mousedown", function (event) {
			event.preventDefault();
			event.stopPropagation();

			const $grid_wrapper = $header_col.closest(".form-grid, .grid-field");
			const $cells = ($grid_wrapper.length ? $grid_wrapper : $(document)).find(
				`.col[data-fieldname="${fieldname}"]`
			);
			const start_x = event.pageX;
			const start_width = $header_col.outerWidth();

			const on_move = (e) => {
				const new_width = Math.max(MIN_WIDTH, start_width + (e.pageX - start_x));
				$cells.each(function () {
					apply_width($(this), new_width);
				});
			};
			const on_up = (e) => {
				$(document).off("mousemove", on_move).off("mouseup", on_up);
				const final_width = Math.max(MIN_WIDTH, start_width + (e.pageX - start_x));
				save_width(fieldname, final_width);
			};
			$(document).on("mousemove", on_move).on("mouseup", on_up);
		});
	}

	function scan(root) {
		apply_stored_widths(root);
		$(root)
			.find(".grid-heading-row .col[data-fieldname]")
			.each(function () {
				bind_handle($(this));
			});
	}

	function inject_style() {
		if (document.getElementById("imf-grid-resize-style")) return;
		const style = document.createElement("style");
		style.id = "imf-grid-resize-style";
		style.textContent = `
			.imf-col-resize-handle {
				position: absolute;
				top: 0; right: -4px; bottom: 0;
				width: 7px;
				cursor: col-resize;
				z-index: 5;
			}
			.imf-col-resize-handle:hover,
			.imf-col-resize-handle:active {
				background: var(--primary, #2490ef);
				opacity: .5;
			}
		`;
		document.head.appendChild(style);
	}

	let scan_timer = null;
	function schedule_scan() {
		clearTimeout(scan_timer);
		scan_timer = setTimeout(() => scan(document), 50);
	}

	$(document).ready(() => {
		inject_style();
		scan(document);
		new MutationObserver((mutations) => {
			for (const m of mutations) {
				if (m.addedNodes && m.addedNodes.length) {
					schedule_scan();
					return;
				}
			}
		}).observe(document.body, { childList: true, subtree: true });
	});
})();
