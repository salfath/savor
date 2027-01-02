import inspect
import unittest
from unittest.mock import MagicMock, patch

import frappe

from ury.ury.api.qris import (
	_apply_provider_update,
	_claim_charge,
	can_transition,
)
from ury.ury.api.ury_kot_generate import kitchen_event_key, resolve_kitchen_revision
from ury.patches.v2_0.audit_r5_schema import _unique_index_exists


class TestQrisLifecycleR5(unittest.TestCase):
	def test_unknown_can_recover_to_refund_states(self):
		self.assertTrue(can_transition("Unknown", "PartialRefund"))
		self.assertTrue(can_transition("Unknown", "Chargeback"))
		self.assertTrue(can_transition("Pending", "PartialRefund"))

	@patch("ury.ury.api.qris._save_qris_payment")
	def test_same_status_updates_later_refund_amount(self, mock_save):
		doc = MagicMock()
		doc.order_id = "SVR-1"
		doc.amount = 20000
		doc.status = "PartialRefund"
		doc.transaction_id = "trx-1"
		doc.refunded_amount = 5000
		doc.net_amount = 15000
		doc.lookup_health = "ok"
		updated, applied = _apply_provider_update(
			doc,
			{
				"order_id": "SVR-1",
				"payment_type": "qris",
				"gross_amount": "20000",
				"status_code": "200",
				"fraud_status": "accept",
				"transaction_status": "partial_refund",
				"transaction_id": "trx-1",
				"refund_amount": "8000",
			},
		)
		self.assertTrue(applied)
		self.assertEqual(updated.refunded_amount, 8000)
		self.assertEqual(updated.net_amount, 12000)
		mock_save.assert_called()

	def test_claim_reads_owner_instead_of_changed_rows(self):
		source = inspect.getsource(_claim_charge)
		self.assertIn("get_value", source)
		self.assertNotIn("row_count", source)

	@patch("ury.ury.api.qris.frappe.db.has_column", return_value=True)
	@patch("ury.ury.api.qris.frappe.db.get_value")
	@patch("ury.ury.api.qris.frappe.db.sql")
	@patch("ury.ury.api.qris.frappe.generate_hash", return_value="owner-a")
	def test_first_claim_succeeds_when_update_is_noop_for_changed_rows(self, _hash, mock_sql, mock_get, _column):
		mock_get.side_effect = ["", "owner-a"]
		doc = MagicMock()
		doc.name = "QRIS-1"
		doc.claim_owner = None
		self.assertTrue(_claim_charge(doc))
		self.assertEqual(doc.claim_owner, "owner-a")
		mock_sql.assert_called()

	@patch("ury.ury.api.qris._set_lookup_health")
	@patch("ury.ury.api.qris._request_midtrans", side_effect=__import__("ury.ury.api.qris", fromlist=["MidtransTransient"]).MidtransTransient("timeout"))
	def test_transient_lookup_does_not_overwrite_settlement(self, _request, mock_health):
		from ury.ury.api.qris import _refresh_from_midtrans

		doc = MagicMock()
		doc.order_id = "SVR-1"
		doc.status = "Settlement"
		updated, applied, lookup = _refresh_from_midtrans(doc)
		self.assertEqual(updated.status, "Settlement")
		self.assertEqual(lookup, "transient")
		self.assertFalse(applied)
		mock_health.assert_called_with(doc, "transient")


class TestKitchenRevisionR5(unittest.TestCase):
	def test_event_key_uses_immutable_revision(self):
		items = [{"item_code": "NASI", "qty": 2}]
		first = kitchen_event_key("INV-1", "Kitchen", "Order Modified", items, revision="2")
		repeat = kitchen_event_key("INV-1", "Kitchen", "Order Modified", [{"item_code": "NASI", "qty": 1}], revision="2")
		self.assertEqual(first, repeat)
		later = kitchen_event_key("INV-1", "Kitchen", "Order Modified", items, revision="4")
		self.assertNotEqual(first, later)

	@patch("ury.ury.api.ury_kot_generate.invoice_item_signature", return_value="sig-2")
	@patch("ury.ury.api.ury_kot_generate.frappe.db.has_column", return_value=True)
	@patch("ury.ury.api.ury_kot_generate.frappe.db.table_exists", return_value=True)
	@patch("ury.ury.api.ury_kot_generate.frappe.get_all")
	def test_retry_reuses_revision_when_signature_matches(self, mock_get_all, *_mocks):
		mock_get_all.return_value = [
			frappe._dict(revision="3", payload='{"signature": "sig-2", "items": []}', status="Done")
		]
		self.assertEqual(resolve_kitchen_revision("INV-1"), "3")


class TestUniqueIndexDetection(unittest.TestCase):
	@patch("ury.patches.v2_0.audit_r5_schema.frappe.db.sql")
	def test_non_unique_zero_is_detected(self, mock_sql):
		mock_sql.return_value = [{"Non_unique": 0, "Key_name": "uniq_qris_transaction_id"}]
		unique, _indexes = _unique_index_exists("tabURY QRIS Payment", "transaction_id")
		self.assertTrue(unique)

	@patch("ury.patches.v2_0.audit_r5_schema.frappe.db.sql")
	def test_non_unique_one_is_not_unique(self, mock_sql):
		mock_sql.return_value = [{"Non_unique": 1, "Key_name": "transaction_id"}]
		unique, _indexes = _unique_index_exists("tabURY QRIS Payment", "transaction_id")
		self.assertFalse(unique)
