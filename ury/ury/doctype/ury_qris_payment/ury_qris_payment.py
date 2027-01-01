# Copyright (c) 2026, Savor and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

class URYQRISPayment(Document):
	def validate(self):
		if self.flags.get("savor_qris_server"):
			return
		frappe.throw(_("Transaksi QRIS hanya dibuat dan diubah oleh server."), frappe.PermissionError)
