import frappe


def _ensure_mode(name, mop_type):
	if frappe.db.exists("Mode of Payment", name):
		return
	frappe.get_doc(
		{
			"doctype": "Mode of Payment",
			"mode_of_payment": name,
			"type": mop_type,
		}
	).insert(ignore_permissions=True)


def execute():
	frappe.reload_doc("ury", "doctype", "ury_restaurant")
	frappe.reload_doc("ury", "doctype", "ury_qris_payment")
	_ensure_mode("QRIS", "Bank")
	_ensure_mode("Kartu", "Bank")
	_ensure_mode("Cash", "Cash")
