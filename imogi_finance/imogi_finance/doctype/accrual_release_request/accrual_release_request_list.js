// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

// Accrual Release Request list: its status is its approval's
frappe.listview_settings["Accrual Release Request"] = {
	add_fields: ["status", "docstatus"],
	after_subject: ["accrual_register", "service_name", "branch"],
	has_indicator_for_draft: 1,
	get_indicator(doc) {
		const colour = { Draft: "gray", "Pending Approval": "orange", Approved: "green", Rejected: "red", Cancelled: "red" };
		return [__(doc.status), colour[doc.status] || "gray", `status,=,${doc.status}`];
	},
};
