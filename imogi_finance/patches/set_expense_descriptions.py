import frappe


def execute():
	"""The Expense Request lines written before their description became a list (Expense Description): each its
	nearest one from it (the demo requests')."""
	from imogi_finance.setup import ensure_expense_descriptions

	frappe.reload_doc("imogi_finance", "doctype", "expense_description")
	ensure_expense_descriptions()
	nearest = {
		"bayar jasa angkut barang": "Jasa kuli & angkut",
		"bayar parkir": "Parkir & transportasi",
		"BBM kendaraan operasional minggu 2 Oktober": "BBM & tol kendaraan",
		"Jasa kuli bongkar muat unit pameran": "Jasa kuli & angkut",
		"Jasa dekorasi pameran mobil bekas Oktober": "Kegiatan pameran",
		"Sewa gedung Bintaro Oktober - porsi Service": "Sewa gedung & kantor",
		"Sewa gedung Bintaro Oktober - porsi Marketing": "Sewa gedung & kantor",
		"Sewa gedung Bintaro Oktober - porsi Finance": "Sewa gedung & kantor",
		"Overhaul 3 kendaraan operasional kantor pusat": "Perbaikan kendaraan",
		"Jasa kuli pindahan gudang Kalimalang": "Jasa kuli & angkut",
		"Tol antar unit ke customer": "BBM & tol kendaraan",
	}
	for old, new in nearest.items():
		if frappe.db.exists("Expense Description", new):
			frappe.db.sql("update `tabExpense Request Item` set description = %s where description = %s", (new, old))
