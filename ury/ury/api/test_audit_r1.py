import unittest
from unittest.mock import MagicMock, patch

import frappe

from ury.ury.api.qris import (
	_apply_provider_update,
	amounts_match,
	assert_qris_ready,
	authorized_qris_amount,
	settlement_covers_qris,
)
from ury.ury.doctype.ury_qris_payment.ury_qris_payment import URYQRISPayment


class TestQrisIntegrity(unittest.TestCase):
	def test_amounts_match_allows_half_rupiah(self):
		self.assertTrue(amounts_match(15000, "15000.00"))
		self.assertFalse(amounts_match(15000, 14900))

	def test_settlement_must_match_exactly(self):
		self.assertTrue(settlement_covers_qris(25000, 25000))
		self.assertFalse(settlement_covers_qris(0, 25000))
		with self.assertRaises(frappe.ValidationError):
			settlement_covers_qris(30000, 25000)

	def test_client_amount_cannot_exceed_invoice(self):
		invoice = MagicMock()
		invoice.rounded_total = 20000
		invoice.grand_total = 20000
		invoice.get.return_value = None
		self.assertEqual(authorized_qris_amount(invoice, 15000), 15000)
		with self.assertRaises(frappe.ValidationError):
			authorized_qris_amount(invoice, 25000)

	def test_cashier_cannot_mutate_qris_row(self):
		doc = URYQRISPayment({"doctype": "URY QRIS Payment", "invoice": "INV-1", "order_id": "SVR-1", "amount": 1000})
		with self.assertRaises(frappe.PermissionError):
			doc.validate()

	@patch("ury.ury.api.qris.midtrans_enabled", return_value=True)
	@patch("ury.ury.api.qris.settled_dynamic_amount", return_value=0)
	def test_static_confirmation_cannot_close_when_dynamic_is_on(self, _settled, _enabled):
		with self.assertRaises(frappe.ValidationError):
			assert_qris_ready(
				"INV-1",
				[{"mode_of_payment": "QRIS", "amount": 15000}],
				qris_static_confirmed=1,
			)

	@patch("ury.ury.api.qris._save_qris_payment")
	def test_webhook_rejects_amount_mismatch(self, mock_save):
		doc = MagicMock()
		doc.order_id = "SVR-1"
		doc.amount = 15000
		doc.status = "Pending"
		doc.transaction_id = None
		updated, applied = _apply_provider_update(
			doc,
			{
				"order_id": "SVR-1",
				"payment_type": "qris",
				"gross_amount": "9000.00",
				"status_code": "200",
				"fraud_status": "accept",
				"transaction_status": "settlement",
				"transaction_id": "trx-1",
			},
		)
		self.assertFalse(applied)
		self.assertEqual(updated.status, "Pending")
		mock_save.assert_not_called()

	@patch("ury.ury.api.qris._save_qris_payment")
	def test_duplicate_settlement_is_idempotent(self, mock_save):
		doc = MagicMock()
		doc.order_id = "SVR-1"
		doc.amount = 15000
		doc.status = "Settlement"
		doc.transaction_id = "trx-1"
		doc.lookup_health = "ok"
		_updated, applied = _apply_provider_update(
			doc,
			{
				"order_id": "SVR-1",
				"payment_type": "qris",
				"gross_amount": "15000.00",
				"status_code": "200",
				"fraud_status": "accept",
				"transaction_status": "settlement",
				"transaction_id": "trx-1",
			},
		)
		self.assertTrue(applied)
		mock_save.assert_not_called()

	@patch("ury.ury.api.qris._save_qris_payment")
	def test_out_of_order_pending_does_not_unwind_settlement(self, mock_save):
		doc = MagicMock()
		doc.order_id = "SVR-1"
		doc.amount = 15000
		doc.status = "Settlement"
		doc.transaction_id = "trx-1"
		updated, applied = _apply_provider_update(
			doc,
			{
				"order_id": "SVR-1",
				"payment_type": "qris",
				"gross_amount": "15000.00",
				"status_code": "201",
				"transaction_status": "pending",
				"transaction_id": "trx-1",
			},
		)
		self.assertFalse(applied)
		self.assertEqual(updated.status, "Settlement")
		mock_save.assert_not_called()

	@patch("ury.ury.api.qris._save_qris_payment")
	def test_refund_after_settlement_requires_reconciliation(self, mock_save):
		doc = MagicMock()
		doc.order_id = "SVR-1"
		doc.amount = 15000
		doc.status = "Settlement"
		doc.transaction_id = "trx-1"
		updated, applied = _apply_provider_update(
			doc,
			{
				"order_id": "SVR-1",
				"payment_type": "qris",
				"gross_amount": "15000.00",
				"status_code": "200",
				"fraud_status": "accept",
				"transaction_status": "refund",
				"transaction_id": "trx-1",
			},
		)
		self.assertTrue(applied)
		self.assertEqual(updated.status, "Cancel")
		mock_save.assert_called_once()


class TestAccessPolicy(unittest.TestCase):
	@patch("ury.ury.api.access.user_branches", return_value=["Cabang A"])
	@patch("ury.ury.api.access.is_central_user", return_value=False)
	@patch("ury.ury.api.access.require_login")
	def test_outlet_user_cannot_read_other_branch(self, _login, _central, _branches):
		from ury.ury.api.access import resolve_branch

		self.assertEqual(resolve_branch("Cabang A"), "Cabang A")
		with self.assertRaises(frappe.PermissionError):
			resolve_branch("Cabang B")

	@patch("ury.ury.api.access.is_central_user", return_value=True)
	@patch("ury.ury.api.access.require_login")
	def test_central_admin_may_view_all_branches(self, _login, _central):
		from ury.ury.api.access import resolve_branch

		self.assertIsNone(resolve_branch("all", allow_all=True))
		self.assertEqual(resolve_branch("Cabang B", allow_all=True), "Cabang B")

	@patch("ury.ury.api.dashboard._sales_summary", return_value=(0, 0))
	@patch("ury.ury.api.dashboard._table_counts", return_value=(0, 0))
	@patch("ury.ury.api.dashboard._pending_kitchen_orders", return_value=0)
	@patch("ury.ury.api.dashboard._active_cashiers", return_value=0)
	@patch("ury.ury.api.dashboard._total_menu_items", return_value=0)
	@patch("ury.ury.api.access.user_branches", return_value=["Cabang A"])
	@patch("ury.ury.api.access.is_central_user", return_value=False)
	@patch("ury.ury.api.dashboard.frappe.get_roles", return_value=["URY Manager"])
	@patch("ury.ury.api.dashboard.frappe.session")
	def test_outlet_manager_cannot_open_other_branch_dashboard(
		self, mock_session, _roles, _central, _branches, *_summaries
	):
		from ury.ury.api.dashboard import get_dashboard_summary

		mock_session.user = "manager@savor.test"
		with self.assertRaises(frappe.PermissionError):
			get_dashboard_summary(branch="Cabang B")


class TestCashierPaymentConsistency(unittest.TestCase):
	def test_non_cash_cannot_exceed_bill(self):
		from ury.ury.api.cashier_payment import validate_cashier_payments

		with patch("ury.ury.api.cashier_payment.assert_qris_ready"):
			with self.assertRaises(frappe.ValidationError):
				validate_cashier_payments(
					"INV-1",
					[{"mode_of_payment": "QRIS", "amount": 30000}],
					25000,
				)

	def test_split_tender_must_cover_bill(self):
		from ury.ury.api.cashier_payment import validate_cashier_payments

		with patch("ury.ury.api.cashier_payment.assert_qris_ready"):
			rows = validate_cashier_payments(
				"INV-1",
				[
					{"mode_of_payment": "Cash", "amount": 10000},
					{"mode_of_payment": "QRIS", "amount": 15000},
				],
				25000,
			)
		self.assertEqual(sum(row["amount"] for row in rows), 25000)
