// Richer Image view cards, configured per doctype through frappe.listview_settings:
//   image_view: {
//       fields:      extra fields to fetch for the cards
//       load:        (items) => Promise of extra data (e.g. prices, stock), passed to details()
//       placeholder: (doc) => ({ icon, color }), shown instead of the initials when there is no image
//       subtitle:    (doc) => text under the title (e.g. the ID when it differs from the title)
//       details:     (doc, extra) => html replacing Frappe's single info line
//   }
(() => {
	const ImageView = frappe.views.ImageView;
	if (!ImageView || ImageView.prototype._imf_cards) return;
	ImageView.prototype._imf_cards = true;

	const config = (view) => view.settings?.image_view;

	const set_fields = ImageView.prototype.set_fields;
	ImageView.prototype.set_fields = function () {
		set_fields.call(this);
		const fields = config(this)?.fields || [];
		this.fields = [...new Set([...this.fields, ...fields])];
	};

	// runs before every render, after the data is loaded
	const get_attached_images = ImageView.prototype.get_attached_images;
	ImageView.prototype.get_attached_images = function () {
		const load = config(this)?.load;
		return Promise.all([
			get_attached_images.call(this),
			load ? load(this.items).then((extra) => (this._at_extra = extra || {})) : null,
		]);
	};

	const item_details_html = ImageView.prototype.item_details_html;
	ImageView.prototype.item_details_html = function (item) {
		const details = config(this)?.details;
		if (!details) return item_details_html.call(this, item);
		return `<div class="at-card-details">${details(item, this._at_extra || {})}</div>`;
	};

	const render_image_view = ImageView.prototype.render_image_view;
	ImageView.prototype.render_image_view = function () {
		render_image_view.call(this);
		const cfg = config(this);
		if (!cfg) return;

		const $cards = this.$result.find(".image-view-container").addClass("at-image-cards");
		$cards.children(".image-view-item").each((i, card) => {
			const item = this.items[i];
			if (!item) return;
			const $card = $(card);

			const placeholder = !item._image_url && cfg.placeholder?.(item);
			if (placeholder) {
				$card
					.find(".placeholder-text")
					.replaceWith(
						`<span class="at-card-placeholder" style="--at-card-color: ${placeholder.color}">${frappe.utils.icon(placeholder.icon, "xl")}</span>`
					);
			}

			if (cfg.subtitle) {
				// an empty line keeps the details of all cards in a row at the same height
				$(`<div class="at-card-subtitle ellipsis"></div>`)
					.text(cfg.subtitle(item) || "\u00a0")
					.insertAfter($card.find(".image-title"));
			}
		});
	};
})();
