import frappe


def execute():
	frappe.reload_doc("ury", "doctype", "ury_qris_payment")
	frappe.reload_doc("ury", "doctype", "ury_pending_kitchen_ticket")
	if frappe.db.table_exists("URY QRIS Payment"):
		frappe.db.sql("update `tabURY QRIS Payment` set transaction_id=NULL where transaction_id=''")
		indexes = frappe.db.sql("show index from `tabURY QRIS Payment` where Column_name='transaction_id'")
		if not indexes:
			frappe.db.sql(
				"alter table `tabURY QRIS Payment` add unique index uniq_qris_transaction_id (transaction_id)"
			)
