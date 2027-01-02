# Copyright (c) 2026, Savor and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

class URYQRISPayment(Document):
	def validate(self):
		if self.transaction_id:
			current_name = self.name if isinstance(self.name, str) else ""
			existing = frappe.db.get_value(
				"URY QRIS Payment",
				{"transaction_id": self.transaction_id, "name": ["!=", current_name]},
				"name",
			)
			if existing:
				frappe.throw(_("ID transaksi QRIS sudah dipakai pada intent lain."))
		if self.flags.get("savor_qris_server"):
			return
		frappe.throw(_("Transaksi QRIS hanya dibuat dan diubah oleh server."), frappe.PermissionError)
