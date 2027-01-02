import frappe


def _unique_index_exists(table, column):
	indexes = frappe.db.sql(
		f"show index from `{table}` where Column_name=%s",
		column,
		as_dict=True,
	)
	return any(row.get("Non_unique") is not None and int(row.get("Non_unique")) == 0 for row in indexes), indexes


def execute():
	frappe.reload_doc("ury", "doctype", "ury_qris_payment")
	frappe.reload_doc("ury", "doctype", "ury_kitchen_event")
	if frappe.db.table_exists("URY Kitchen Event"):
		unique, indexes = _unique_index_exists("tabURY Kitchen Event", "event_key")
		if not unique:
			if indexes:
				index_name = indexes[0].get("Key_name")
				if index_name and index_name != "PRIMARY":
					frappe.db.sql(f"alter table `tabURY Kitchen Event` drop index `{index_name}`")
			frappe.db.sql(
				"alter table `tabURY Kitchen Event` add unique index uniq_kitchen_event_key (event_key)"
			)
	if not frappe.db.table_exists("URY QRIS Payment"):
		return

	frappe.db.sql("update `tabURY QRIS Payment` set transaction_id=NULL where transaction_id=''")
	duplicates = frappe.db.sql(
		"""
		select transaction_id, count(*) as total
		from `tabURY QRIS Payment`
		where transaction_id is not null
		group by transaction_id
		having count(*) > 1
		""",
		as_dict=True,
	)
	if duplicates:
		frappe.throw("Tidak dapat membuat indeks unik transaction_id karena masih ada duplikat.")

	unique, indexes = _unique_index_exists("tabURY QRIS Payment", "transaction_id")
	if not unique:
		if indexes:
			index_name = indexes[0].get("Key_name")
			if index_name and index_name != "PRIMARY":
				frappe.db.sql(f"alter table `tabURY QRIS Payment` drop index `{index_name}`")
		frappe.db.sql(
			"alter table `tabURY QRIS Payment` add unique index uniq_qris_transaction_id (transaction_id)"
		)
