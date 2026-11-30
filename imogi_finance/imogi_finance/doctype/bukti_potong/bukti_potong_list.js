// Bukti Potong list: each withholding's status by its direction (In: received from a customer; Out: issued by us)
frappe.listview_settings["Bukti Potong"] = {
	add_fields: ["status", "direction"],
	get_indicator(doc) {
		if (doc.status === "Cancelled") return [__("Cancelled"), "red", "status,=,Cancelled"];
		if (doc.direction === "In")
			return doc.status === "Complete"
				? [__("Bupot Diterima"), "green", "status,=,Complete|direction,=,In"]
				: [__("Menunggu Bupot"), "orange", "status,=,Pending|direction,=,In"];
		return doc.status === "Complete"
			? [__("Bupot Terbit"), "green", "status,=,Complete|direction,=,Out"]
			: [__("Belum Terbit"), "orange", "status,=,Pending|direction,=,Out"];
	},
};
