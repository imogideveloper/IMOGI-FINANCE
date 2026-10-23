// List view column layout. By default, on every doctype: the ID first and the status last.
// Per doctype through frappe.listview_settings:
//   subject_field: fieldname (or "name" for the ID, the default) shown in the first (clickable) column
//                  instead of the title field; null keeps Frappe's title first
//   status_last:   move the status indicator column to the far right (default true)
//   column_order:  fieldnames listed in the order they should appear; only those columns
//                  are rearranged, among the slots they already occupy
//   after_subject: fieldnames moved right next to the first (subject) column, in this order
//   drop_columns:  fieldnames (or "name" for the ID) not shown as columns, e.g. the ID when it repeats the
//                  subject
(() => {
	const ListView = frappe.views.ListView;
	if (!ListView || ListView.prototype._imf_columns) return;

	const setup_columns = ListView.prototype.setup_columns;
	ListView.prototype._imf_columns = true;
	ListView.prototype.setup_columns = function () {
		setup_columns.call(this);

		const {
			subject_field = "name",
			status_last = true,
			column_order,
			after_subject,
			drop_columns,
		} = this.settings || {};
		const subject = this.columns[0];

		if (subject_field && subject?.type === "Subject" && subject.df?.fieldname !== subject_field) {
			// "name" (ID) has no docfield, so build the same df Frappe uses for its ID column
			const df =
				subject_field === "name"
					? { label: __("ID"), fieldname: "name" }
					: frappe.meta.get_docfield(this.doctype, subject_field);
			if (df) {
				this.columns = this.columns.filter((col) => col.df?.fieldname !== subject_field);
				const title_df = subject.df;
				this.columns[0] = { type: "Subject", df };
				// keep the original title right after the subject (index 1 is the tag column)
				this.columns.splice(2, 0, { type: "Field", df: title_df });
			}
		}

		if (drop_columns?.length) {
			this.columns = this.columns.filter((col, i) => i === 0 || !drop_columns.includes(col.df?.fieldname));
		}

		if (after_subject?.length) {
			const moved = after_subject
				.map((fieldname) => this.columns.find((col) => col.df?.fieldname === fieldname))
				.filter(Boolean);
			this.columns = this.columns.filter((col) => !moved.includes(col));
			// the tag column, when right after the subject, stays with it
			const at = this.columns[1]?.type === "Tag" ? 2 : 1;
			this.columns.splice(at, 0, ...moved);
		}

		if (status_last) {
			const i = this.columns.findIndex((col) => col.type === "Status");
			if (i > -1) this.columns.push(...this.columns.splice(i, 1));
		}

		if (column_order?.length) {
			const rank = (col) => column_order.indexOf(col.df?.fieldname);
			const slots = this.columns.map((col, i) => i).filter((i) => rank(this.columns[i]) > -1);
			const ordered = slots.map((i) => this.columns[i]).sort((a, b) => rank(a) - rank(b));
			slots.forEach((slot, i) => (this.columns[slot] = ordered[i]));
		}
	};
})();
