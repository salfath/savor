import frappe
from frappe.tests.utils import FrappeTestCase

from ury.ury.api.menu_stock import assert_menu_stock_available
from ury.ury.api.payment_boundary import assert_pos_invoice_submit_payments
from ury.ury.api.qris import midtrans_enabled
from ury.ury.hooks.ury_pos_invoice import before_submit


class TestAuditR2Integration(FrappeTestCase):
	def setUp(self):
		super().setUp()
		self.profile = frappe.db.get_value(
			"POS Profile",
			{},
			["name", "company", "branch", "warehouse", "customer"],
			as_dict=True,
		)
		if not self.profile:
			from ury.ury.api.audit_r4_fixtures import ensure_audit_fixtures

			self.profile = ensure_audit_fixtures().profile

	def _memory_invoice(self, payments=None):
		invoice = frappe.new_doc("POS Invoice")
		invoice.name = "INV-R2-MEMORY"
		invoice.company = self.profile.company
		invoice.pos_profile = self.profile.name
		invoice.branch = self.profile.branch
		invoice.customer = self.profile.customer
		invoice.rounded_total = 10000
		invoice.grand_total = 10000
		invoice.invoice_printed = 1
		invoice.set("payments", [])
		for row in payments or []:
			invoice.append("payments", row)
		return invoice

	def test_standard_submit_without_payments_is_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			assert_pos_invoice_submit_payments(self._memory_invoice())

	def test_standard_submit_without_settlement_is_rejected(self):
		invoice = self._memory_invoice([{"mode_of_payment": "QRIS", "amount": 10000}])
		if midtrans_enabled():
			with self.assertRaises(frappe.ValidationError):
				before_submit(invoice, "before_submit")
		else:
			with self.assertRaises(frappe.ValidationError):
				assert_pos_invoice_submit_payments(invoice, qris_static_confirmed=0)

	def test_cash_submit_boundary_accepts_covered_tender(self):
		invoice = self._memory_invoice([{"mode_of_payment": "Cash", "amount": 10000}])
		assert_pos_invoice_submit_payments(invoice)

	def test_edit_qty_beyond_stock_is_rejected_when_tracked(self):
		if not self.profile.warehouse:
			self.fail("Gudang POS Profile wajib diisi")
		from ury.ury.api.audit_r4_fixtures import AUDIT_STOCK_ITEM, ensure_audit_fixtures

		ensure_audit_fixtures()
		stock_item = frappe.db.get_value(
			"Item",
			AUDIT_STOCK_ITEM,
			["name", "item_name"],
			as_dict=True,
		)
		if not stock_item:
			self.fail("Item stok fixture wajib tersedia")
		bin_qty = frappe.db.get_value(
			"Bin",
			{"item_code": stock_item.name, "warehouse": self.profile.warehouse},
			"actual_qty",
		) or 0
		with self.assertRaises(frappe.ValidationError):
			assert_menu_stock_available(
				[{"item": stock_item.name, "item_name": stock_item.item_name, "qty": float(bin_qty) + 2}],
				self.profile.name,
			)
