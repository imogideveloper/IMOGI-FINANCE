// ════════════════════════════════════════════════════════════════════
// CONFIGURE COLUMNS (Order Lines) - dropdown inline ala Odoo
//
// Frappe punya fitur bawaan setara (gear icon di header grid -> modal
// dialog "Configure Columns"), tapi bos minta tampilannya dropdown inline
// nempel di gear, bukan modal - jadi gear bawaan itu di-retarget ke
// dropdown kustom ini, bukan dibikin tombol baru.
//
// Hanya 3 kolom yang benar2 opsional (field ini di Sales Order Item punya
// in_list_view=0 secara default - lihat property_setter "Sales Order
// Item-supplier-label" dan custom_field "custom_route"/"custom_lead_time"):
//   - Allowed Vendor (fieldname: supplier)
//   - Route (fieldname: custom_route)
//   - Lead Time (fieldname: custom_lead_time)
// 12 kolom lainnya (Product, Description, Cost Center, Disc. Type, Disc.,
// Qty, Delivered, Invoiced, UoM, Price, Tax, Total) sudah wajib tampil
// lewat in_list_view=1 di meta sendiri - JS ini sama sekali tidak
// menyentuhnya, cuma mengatur 3 kolom opsional di atas.
//
// Preference disimpan per-browser di localStorage, bukan di User Settings
// server-side milik Frappe - grid.set_column_disp_in_list_view() sendiri
// cuma grid-local in-memory, jadi tanpa localStorage pilihan akan hilang
// tiap reload.
// ════════════════════════════════════════════════════════════════════

frappe.ui.form.on("Sales Order", {
    refresh(frm) {
        setup_order_lines_column_picker(frm);
        // Toolbar/grid can render asynchronously in different phases.
        [250, 700, 1400].forEach((ms) => {
            setTimeout(() => setup_order_lines_column_picker(frm), ms);
        });
    },
});

const ORDER_LINES_OPTIONAL_COLUMNS = [
    { fieldname: "supplier", label: "Allowed Vendor" },
    { fieldname: "custom_route", label: "Route" },
    { fieldname: "custom_lead_time", label: "Lead Time" },
];
// Preference stores the SHOWN optional fieldnames (opt-in), not hidden ones
// - these 3 columns default to off, so "nothing saved yet" must mean
// "nothing shown", the inverse of an all-shown-by-default list.
const ORDER_LINES_COLUMNS_STORAGE_KEY = "imogi_so_items_shown_optional_columns";

if (!document.getElementById("imogi-so-col-picker-style")) {
    const s = document.createElement("style");
    s.id = "imogi-so-col-picker-style";
    // `position:fixed` (not `absolute` nested under the gear) because the
    // gear's own cell (`.col.grid-static-col.pointer`) - and a couple of its
    // ancestors (`.form-grid`, `.form-grid-container`) - carry Frappe's own
    // `overflow:hidden`. A dropdown appended inside the gear cell as
    // `absolute` is clipped to that ~30x32px cell and never visibly escapes
    // it, even though it's technically present and "visible" in the DOM.
    // Appending to `<body>` with `fixed` positioning (top/left computed from
    // the gear's `getBoundingClientRect()` in JS) sidesteps every one of
    // those ancestor clips.
    s.textContent = "#imogi-so-col-dd{display:none;position:fixed;background:var(--fg-color,#fff);border:1px solid var(--border-color,#d1d8dd);border-radius:8px;min-width:200px;max-height:320px;overflow-y:auto;z-index:9999;padding:6px 0;box-shadow:var(--shadow-lg,0 4px 16px rgba(0,0,0,.12))}"
        + "#imogi-so-col-dd.is-open{display:block}"
        + ".imogi-so-col-opt{display:flex;align-items:center;gap:8px;padding:7px 12px;cursor:pointer;font-size:13px;color:#36414c}"
        + ".imogi-so-col-opt:hover{background:#f5f7fa}"
        + ".imogi-so-col-opt input{margin:0}";
    document.head.appendChild(s);
}

function get_shown_order_lines_columns() {
    try {
        return JSON.parse(localStorage.getItem(ORDER_LINES_COLUMNS_STORAGE_KEY) || "[]");
    } catch (e) {
        return [];
    }
}

function save_shown_order_lines_columns(shown) {
    try {
        localStorage.setItem(ORDER_LINES_COLUMNS_STORAGE_KEY, JSON.stringify(shown));
    } catch (e) {
        // private window / storage blocked - picker still works for this
        // page load, it just won't persist across reloads.
    }
}

function apply_order_lines_column_visibility(grid, shown) {
    const shown_set = new Set(shown);
    const shown_fieldnames = ORDER_LINES_OPTIONAL_COLUMNS.filter((col) => shown_set.has(col.fieldname)).map((col) => col.fieldname);
    const hidden_fieldnames = ORDER_LINES_OPTIONAL_COLUMNS.filter((col) => !shown_set.has(col.fieldname)).map((col) => col.fieldname);
    // `set_column_disp_in_list_view` accepts an array of fieldnames - one
    // call per show/hide group instead of 3 separate calls, so only one
    // `debounced_refresh()` gets scheduled per visibility change.
    if (shown_fieldnames.length) grid.set_column_disp_in_list_view(shown_fieldnames, true);
    if (hidden_fieldnames.length) grid.set_column_disp_in_list_view(hidden_fieldnames, false);
}

function setup_order_lines_column_picker(frm) {
    const grid_field = frm.fields_dict?.items;
    const grid = grid_field?.grid;
    if (!grid || !grid.wrapper || grid.__imogi_col_picker_patched) return;
    grid.__imogi_col_picker_patched = true;

    // `make_head()` tears down and recreates the header `.grid-row` (and its
    // gear button) on every `grid.refresh()` - not just the initial render,
    // but also after add/remove row, since those call the same debounced
    // refresh. Patching `make_head` itself (once, on the grid instance)
    // instead of binding to today's gear element is what keeps the dropdown
    // wired up across all of those rebuilds, rather than only working until
    // the first row is added.
    //
    // Deliberately NOT re-applying column visibility here on every
    // make_head() call: `set_column_disp_in_list_view()` itself schedules
    // another `debounced_refresh()` (-> another `refresh()` -> another
    // `make_head()`), so doing that unconditionally on every make_head would
    // be an infinite refresh loop. It isn't needed anyway - once set, the
    // hidden fieldnames live in `grid.column_disp_overrides`, which
    // `setup_fields()` (called by every `refresh()`, before `make_head()`)
    // already re-applies to the grid's docfields every single refresh on
    // its own.
    const original_make_head = grid.make_head.bind(grid);
    grid.make_head = function () {
        const result = original_make_head();
        bind_order_lines_gear(grid);
        return result;
    };

    bind_order_lines_gear(grid);
    apply_order_lines_column_visibility(grid, get_shown_order_lines_columns());
}

function bind_order_lines_gear(grid) {
    const $gear = $(grid.wrapper).find(".grid-heading-row .grid-static-col.pointer");
    if (!$gear.length) return;

    // Retarget the native gear click: open our dropdown instead of Frappe's
    // own "Configure Columns" modal dialog. `.off("click")` (not just a
    // namespaced unbind) is required here - Frappe's own handler is bound
    // unnamespaced in add_column_configure_button(), and jQuery fires
    // same-element handlers in registration order, so an un-namespaced
    // handler bound first would still fire the native dialog before a
    // merely-namespaced handler added afterward gets a turn to call
    // stopImmediatePropagation.
    $gear.off("click").on("click.imogi_col_picker", function (e) {
        e.preventDefault();
        toggle_order_lines_column_dropdown($gear, grid);
        return false;
    });
}

function toggle_order_lines_column_dropdown($gear, grid) {
    let $dd = $("#imogi-so-col-dd");
    if ($dd.length) {
        $dd.remove();
        return;
    }

    const shown = new Set(get_shown_order_lines_columns());
    const rows_html = ORDER_LINES_OPTIONAL_COLUMNS.map((col) => {
        const checked = shown.has(col.fieldname) ? "checked" : "";
        return `<label class="imogi-so-col-opt">
                <input type="checkbox" data-fieldname="${col.fieldname}" ${checked}>
                <span>${__(col.label)}</span>
            </label>`;
    }).join("");

    $dd = $(`<div id="imogi-so-col-dd" class="is-open">${rows_html}</div>`);
    // Appended to <body>, not inside the gear cell - see the `position:fixed`
    // comment on the stylesheet above for why. Right-aligned under the gear,
    // same visual spot the old nested-absolute version aimed for.
    $("body").append($dd);
    const gear_box = $gear[0].getBoundingClientRect();
    $dd.css({ top: gear_box.bottom + 4, left: gear_box.right - $dd.outerWidth() });

    $dd.on("click", (e) => e.stopPropagation());
    $dd.on("change", "input[type=checkbox]", function () {
        const fieldname = $(this).data("fieldname");
        const is_checked = $(this).is(":checked");
        const shown_cols = get_shown_order_lines_columns().filter((f) => f !== fieldname);
        if (is_checked) shown_cols.push(fieldname);
        save_shown_order_lines_columns(shown_cols);
        apply_order_lines_column_visibility(grid, shown_cols);
    });

    $(document).off("click.imogi_so_col_dd").on("click.imogi_so_col_dd", function () {
        $dd.remove();
    });
}
