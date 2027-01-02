import unittest
from unittest.mock import MagicMock, patch

import frappe

from ury.ury.api.permissions import pos_invoice_query, qris_payment_query
from ury.ury.api.qris import (
	_normalize_status,
	can_transition,
	cluster_open_ledger,
	settled_dynamic_amount,
)
from ury.ury.api.ury_kot_generate import kitchen_event_key


class TestQrisRecoveryContract(unittest.TestCase):
	def test_partial_refund_and_chargeback_are_explicit_states(self):
		self.assertEqual(_normalize_status({"transaction_status": "partial_refund"}), "PartialRefund")
		self.assertEqual(_normalize_status({"transaction_status": "chargeback"}), "Chargeback")
		self.assertTrue(can_transition("Initiated", "Unknown"))
		self.assertTrue(can_transition("Settlement", "PartialRefund"))
		self.assertFalse(can_transition("PartialRefund", "Settlement"))

	@patch("ury.ury.api.qris.frappe.db.table_exists", return_value=True)
	@patch("ury.ury.api.qris.frappe.db.has_column", return_value=True)
	@patch("ury.ury.api.qris.frappe.get_all")
	def test_partial_refund_keeps_net_funds(self, mock_get_all, _column, _table):
		mock_get_all.return_value = [
			frappe._dict(amount=20000, net_amount=12000, refunded_amount=8000, transaction_id="trx", status="PartialRefund")
		]
		self.assertEqual(settled_dynamic_amount("INV-1"), 12000)

	@patch("ury.ury.api.qris.cluster_open_intents", return_value=[frappe._dict(name="QRIS-1", status="Pending", amount=15000)])
	@patch("ury.ury.api.qris.cluster_invoice_names", return_value=["INV-1"])
	@patch("ury.ury.api.qris.settled_dynamic_amount", return_value=0)
	def test_pending_intent_blocks_ledger_even_if_provider_disabled(self, _settled, _names, _intents):
		ledger = cluster_open_ledger(["INV-1"])
		self.assertTrue(ledger["blocked"])
		self.assertTrue(ledger["pending"])

	@patch("ury.ury.api.qris._request_midtrans")
	@patch("ury.ury.api.qris._save_qris_payment")
	def test_not_found_retries_post_with_same_order_id(self, _save, mock_request):
		from ury.ury.api.qris import MidtransNotFound, _charge_provider

		doc = MagicMock()
		doc.name = "QRIS-1"
		doc.order_id = "SVR-STABLE"
		doc.amount = 15000
		doc.status = "Initiated"
		doc.claim_owner = "owner-1"
		doc.qr_url = None
		doc.qr_string = None
		mock_request.side_effect = [
			MidtransNotFound("lost"),
			MidtransNotFound("lost"),
			{
				"order_id": "SVR-STABLE",
				"transaction_status": "pending",
				"gross_amount": "15000",
				"payment_type": "qris",
				"transaction_id": "trx-1",
				"status_code": "201",
				"actions": [{"name": "generate-qr-code", "url": "https://example.test/qr"}],
			},
		]
		with patch("ury.ury.api.qris._claim_charge", return_value=True), patch(
			"ury.ury.api.qris._apply_provider_update", return_value=(doc, True)
		):
			payload = _charge_provider(doc)
		self.assertEqual(payload["order_id"], "SVR-STABLE")
		self.assertEqual(mock_request.call_args_list[-1].args[0], "POST")

	def test_charge_claim_requires_empty_or_same_owner(self):
		import inspect

		from ury.ury.api.qris import _claim_charge

		source = inspect.getsource(_claim_charge)
		self.assertNotIn("qr_url", source)
		self.assertIn("claim_owner", source)


class TestAuthorizationFailClosed(unittest.TestCase):
	@patch("ury.ury.api.permissions.is_central_user", return_value=False)
	@patch("ury.ury.api.permissions.user_branches", return_value=[])
	def test_unmapped_user_is_unconditionally_denied(self, _branches, _central):
		self.assertEqual(pos_invoice_query("kasir-tanpa-cabang"), "1=0")
		self.assertEqual(qris_payment_query("kasir-tanpa-cabang"), "1=0")


class TestKitchenEventKey(unittest.TestCase):
	def test_same_delta_is_idempotent(self):
		items = [{"item_code": "NASI", "qty": 1}]
		first = kitchen_event_key("INV-1", "Kitchen", "Order Modified", items, revision="rev-1")
		second = kitchen_event_key("INV-1", "Kitchen", "Order Modified", items, revision="rev-1")
		self.assertEqual(first, second)
		other = kitchen_event_key("INV-1", "Bar", "Order Modified", items, revision="rev-1")
		self.assertNotEqual(first, other)
		later = kitchen_event_key("INV-1", "Kitchen", "Order Modified", items, revision="rev-2")
		self.assertNotEqual(first, later)
