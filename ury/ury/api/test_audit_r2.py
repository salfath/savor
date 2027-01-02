import unittest
from unittest.mock import MagicMock, patch

import frappe

from ury.ury.api.payment_boundary import (
	assert_pos_invoice_cancel_safe,
	assert_pos_invoice_submit_payments,
)
from ury.ury.api.permissions import pos_invoice_has_permission, pos_invoice_query, qris_payment_query
from ury.ury.api.qris import (
	_apply_provider_update,
	assert_qris_ready,
	can_transition,
	payload_is_complete,
	provider_is_qris,
)


def _invoice(**overrides):
	doc = MagicMock()
	doc.name = "INV-1"
	doc.pos_profile = "POS-1"
	doc.branch = "Cabang A"
	doc.company = "Savor"
	doc.rounded_total = 25000
	doc.grand_total = 25000
	doc.payments = [frappe._dict({"mode_of_payment": "Cash", "amount": 25000, "reference_no": None})]
	doc.flags = frappe._dict()
	doc.get.side_effect = lambda key, default=None: {
		"payments": doc.payments,
		"custom_merged_pos_invoice": None,
	}.get(key, default)
	for key, value in overrides.items():
		setattr(doc, key, value)
	return doc


class TestQrisLifecycleContract(unittest.TestCase):
	def test_incomplete_payload_is_rejected(self):
		self.assertFalse(payload_is_complete({"order_id": "SVR-1", "transaction_status": "settlement"}))
		self.assertFalse(provider_is_qris({"payment_type": ""}))

	def test_cancel_cannot_become_settlement(self):
		self.assertFalse(can_transition("Cancel", "Settlement"))
		self.assertFalse(can_transition("Expire", "Settlement"))
		self.assertTrue(can_transition("Pending", "Settlement"))
		self.assertTrue(can_transition("Settlement", "Cancel"))

	@patch("ury.ury.api.qris._save_qris_payment")
	def test_incomplete_provider_update_is_ignored(self, mock_save):
		doc = MagicMock()
		doc.order_id = "SVR-1"
		doc.amount = 15000
		doc.status = "Pending"
		doc.transaction_id = None
		updated, applied = _apply_provider_update(
			doc,
			{"order_id": "SVR-1", "transaction_status": "settlement", "gross_amount": "15000.00"},
		)
		self.assertFalse(applied)
		self.assertEqual(updated.status, "Pending")
		mock_save.assert_not_called()

	@patch("ury.ury.api.qris._save_qris_payment")
	def test_stale_cancel_to_settlement_is_ignored(self, mock_save):
		doc = MagicMock()
		doc.order_id = "SVR-1"
		doc.amount = 15000
		doc.status = "Cancel"
		doc.transaction_id = "trx-1"
		updated, applied = _apply_provider_update(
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
		self.assertFalse(applied)
		self.assertEqual(updated.status, "Cancel")
		mock_save.assert_not_called()

	@patch("ury.ury.api.qris.midtrans_enabled", return_value=True)
	@patch("ury.ury.api.qris.settled_dynamic_amount", return_value=15000)
	@patch("ury.ury.api.qris.active_dynamic_intent", return_value=frappe._dict(status="Settlement", amount=15000))
	def test_non_qris_close_is_rejected_when_settlement_exists(self, *_mocks):
		with self.assertRaises(frappe.ValidationError):
			assert_qris_ready("INV-1", [{"mode_of_payment": "Cash", "amount": 15000}])


class TestPaymentBoundary(unittest.TestCase):
	@patch("ury.ury.api.payment_boundary.lock_invoice_cluster")
	@patch("ury.ury.api.payment_boundary.assert_invoice_profile_consistency")
	@patch("ury.ury.api.payment_boundary.validate_cashier_payments")
	@patch("ury.ury.api.payment_boundary.assert_provider_ledger_consistency")
	def test_standard_submit_requires_payments(self, _ledger, _validate, _profile, _lock):
		doc = _invoice(payments=[])
		doc.get.side_effect = lambda key, default=None: {"payments": [], "custom_merged_pos_invoice": None}.get(key, default)
		with self.assertRaises(frappe.ValidationError):
			assert_pos_invoice_submit_payments(doc)

	@patch("ury.ury.api.payment_boundary.lock_invoice_cluster")
	@patch("ury.ury.api.payment_boundary.frappe.db.exists", return_value=False)
	@patch("ury.ury.api.payment_boundary.assert_invoice_profile_consistency")
	@patch("ury.ury.api.payment_boundary.validate_cashier_payments", return_value=[{"mode_of_payment": "Cash", "amount": 25000}])
	@patch("ury.ury.api.payment_boundary.assert_provider_ledger_consistency")
	def test_mixed_tender_submit_uses_invoice_payments(self, mock_ledger, mock_validate, _profile, _exists, _lock):
		doc = _invoice(
			payments=[
				frappe._dict({"mode_of_payment": "Cash", "amount": 10000}),
				frappe._dict({"mode_of_payment": "QRIS", "amount": 15000}),
			]
		)
		doc.get.side_effect = lambda key, default=None: {
			"payments": doc.payments,
			"custom_merged_pos_invoice": None,
		}.get(key, default)
		assert_pos_invoice_submit_payments(doc, qris_static_confirmed=1)
		mock_validate.assert_called_once()
		mock_ledger.assert_called_once()

	@patch("ury.ury.api.payment_boundary.lock_invoice_cluster")
	@patch("ury.ury.api.payment_boundary.cluster_open_ledger", return_value={"blocked": True, "pending": False, "open_amount": 15000})
	def test_cancel_is_blocked_when_qris_is_settled(self, _ledger, _lock):
		with self.assertRaises(frappe.ValidationError):
			assert_pos_invoice_cancel_safe(_invoice())


class TestAuthorizationMatrix(unittest.TestCase):
	@patch("ury.ury.api.permissions.is_central_user", return_value=False)
	@patch("ury.ury.api.permissions.user_branches", return_value=["Cabang A"])
	def test_outlet_invoice_query_is_branch_scoped(self, _branches, _central):
		query = pos_invoice_query("kasir-a")
		self.assertIn("Cabang A", query)
		self.assertNotIn("Cabang B", query)

	def test_guest_invoice_query_is_denied(self):
		self.assertEqual(pos_invoice_query("Guest"), "1=0")
		self.assertEqual(qris_payment_query("Guest"), "1=0")

	@patch("ury.ury.api.permissions.is_central_user", return_value=False)
	@patch("ury.ury.api.permissions.user_branches", return_value=["Cabang A"])
	def test_outlet_cannot_open_other_branch_invoice(self, _branches, _central):
		self.assertTrue(pos_invoice_has_permission(frappe._dict(branch="Cabang A"), user="kasir-a"))
		self.assertFalse(pos_invoice_has_permission(frappe._dict(branch="Cabang B"), user="kasir-a"))
		self.assertFalse(pos_invoice_has_permission(frappe._dict(branch=None), user="kasir-a"))

	@patch("ury.ury.api.dashboard.frappe.db.exists", return_value=True)
	@patch("ury.ury.api.access.require_roles")
	def test_module_records_reject_unknown_doctype(self, _roles, _exists):
		from ury.ury.api.dashboard import get_module_records

		with self.assertRaises(frappe.PermissionError):
			get_module_records("User Permission", branch="Cabang A")

	@patch("ury.ury.api.access.require_login")
	@patch("ury.ury.api.access.is_central_user", return_value=False)
	@patch("ury.ury.api.access.user_branches", return_value=["Cabang A"])
	@patch("ury.ury.api.access._roles", return_value={"URY Cashier"})
	def test_cashier_dashboard_rejects_other_branch(self, *_mocks):
		from ury.ury.api.ury_dashboard import get_dashboard_stats

		with patch("ury.ury.api.ury_dashboard.frappe.session") as dash_session, patch(
			"ury.ury.api.access.frappe.session"
		) as access_session:
			dash_session.user = "kasir-a"
			access_session.user = "kasir-a"
			with self.assertRaises(frappe.PermissionError):
				get_dashboard_stats(branch="Cabang B")

	@patch("ury.ury.api.menu_stock.frappe.db.get_value", return_value=None)
	def test_menu_stock_rejects_profile_without_branch(self, _branch):
		from ury.ury.api.menu_stock import get_menu_stock

		with patch("ury.ury.api.access.require_roles"):
			with self.assertRaises(frappe.ValidationError):
				get_menu_stock("POS-TANPA-CABANG", items=[])


class TestChargeAccountMapping(unittest.TestCase):
	@patch("ury.ury.api.bill_charges.frappe.db.get_value")
	def test_missing_account_fails_closed(self, mock_get):
		from ury.ury.api.bill_charges import _charge_account

		mock_get.return_value = None
		with self.assertRaises(frappe.ValidationError):
			_charge_account({"company": "Savor"}, "service_charge_account")

	@patch("ury.ury.api.bill_charges.frappe.db.get_value", return_value=frappe._dict(company="Savor", is_group=1, root_type="Liability"))
	def test_group_account_is_rejected(self, _get):
		from ury.ury.api.bill_charges import _charge_account

		with self.assertRaises(frappe.ValidationError):
			_charge_account({"company": "Savor", "service_charge_account": "Tax Group"}, "service_charge_account")
