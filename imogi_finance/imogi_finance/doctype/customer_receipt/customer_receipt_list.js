// Customer Receipt list: each receipt's indicator its collection status (customer_receipt.py update_receipt keeps it
// as its payments are submitted / cancelled), not just Submitted: Issued (nothing paid yet; past its Pay By:
// Overdue), Partially Paid, Paid, Cancelled
frappe.listview_settings["Customer Receipt"] = {
	add_fields: ["status", "due_date", "outstanding_amount"],
	get_indicator(doc) {
		if (doc.docstatus === 0) return [__("Draft"), "gray", "docstatus,=,0"];
		if (doc.docstatus === 2 || doc.status === "Cancelled") return [__("Cancelled"), "red", "status,=,Cancelled"];
		if (doc.status === "Paid") return [__("Paid"), "green", "status,=,Paid"];
		const overdue = doc.due_date && doc.due_date < frappe.datetime.get_today() && flt(doc.outstanding_amount) > 0;
		if (overdue) return [__("Overdue"), "red", `status,in,Issued|Partially Paid`];
		if (doc.status === "Partially Paid") return [__("Partially Paid"), "orange", "status,=,Partially Paid"];
		return [__("Issued"), "blue", "status,=,Issued"];
	},
};
