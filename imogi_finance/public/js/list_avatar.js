// List view avatar: a round photo before the subject of each row, from the doctype's image field (e.g. the
// Employee's photo), or the initials of its title when there is none. Per doctype through
// frappe.listview_settings:
//   avatar: true, or { title_field } to take the initials from another field than the doctype's title
(() => {
	const ListView = frappe.views.ListView;
	if (!ListView || ListView.prototype._imf_avatar) return;
	ListView.prototype._imf_avatar = true;

	const setup_columns = ListView.prototype.setup_columns;
	ListView.prototype.setup_columns = function () {
		setup_columns.apply(this, arguments);
		// the image and the title fetched with the rows
		const fields = avatar_fields(this);
		if (fields) this.settings.add_fields = [...new Set([...(this.settings.add_fields || []), ...fields])];
	};

	const get_subject_element = ListView.prototype.get_subject_element;
	ListView.prototype.get_subject_element = function (doc, title) {
		const div = get_subject_element.apply(this, arguments);
		const fields = avatar_fields(this);
		const link = div.querySelector("a");
		if (fields && link) {
			const [image_field, title_field] = fields;
			const label = doc[title_field] || title || doc.name;
			const avatar = document.createElement("span");
			avatar.className = "at-list-avatar";
			// get_avatar, not avatar: that one falls back to the signed-in user's photo
			avatar.innerHTML = frappe.get_avatar("avatar-small", label, doc[image_field] || null);
			link.parentNode.insertBefore(avatar, link);
			link.parentNode.classList.add("at-with-avatar");
		}
		return div;
	};

	function avatar_fields(view) {
		const option = view.settings?.avatar;
		const image_field = view.meta?.image_field;
		if (!option || !image_field) return null;
		const title_field = (typeof option === "object" && option.title_field) || view.meta.title_field || "name";
		return [image_field, title_field];
	}
})();
