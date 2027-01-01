import frappe


def execute():
	frappe.reload_doc("ury", "doctype", "ury_qris_payment")
	if frappe.db.exists("DocType", "URY Pending Kitchen Ticket"):
		frappe.reload_doc("ury", "doctype", "ury_pending_kitchen_ticket")
