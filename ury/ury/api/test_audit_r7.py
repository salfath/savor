# Copyright (c) 2026, Savor and contributors
# For license information, please see license.txt

import inspect
import unittest
from unittest.mock import MagicMock, patch

from ury.ury.api.payment_boundary import assert_pos_invoice_submit_payments
from ury.ury.api.qris import _refresh_from_midtrans, refresh_cluster_from_provider


class TestAuditR7LookupContract(unittest.TestCase):
	@patch("ury.ury.api.qris._set_lookup_health")
	@patch("ury.ury.api.qris._apply_provider_update", return_value=(MagicMock(status="Settlement"), False))
	@patch("ury.ury.api.qris._request_midtrans", return_value={"order_id": "SVR-1"})
	def test_rejected_provider_payload_is_invalid_lookup(self, _request, _apply, mock_health):
		doc = MagicMock()
		doc.order_id = "SVR-1"
		doc.status = "Settlement"
		updated, applied, lookup = _refresh_from_midtrans(doc)
		self.assertEqual(updated.status, "Settlement")
		self.assertFalse(applied)
		self.assertEqual(lookup, "invalid")
		mock_health.assert_called_with(updated, "invalid")

	def test_submit_refresh_requires_successful_applied_lookup(self):
		source = inspect.getsource(refresh_cluster_from_provider)
		self.assertIn('lookup != "ok"', source)
		self.assertIn("not applied", source)
		submit = inspect.getsource(assert_pos_invoice_submit_payments)
		self.assertIn("refresh_cluster_from_provider", submit)
		self.assertIn("fail_closed=True", submit)

	def test_invalid_payload_logging_keeps_short_error_title(self):
		from ury.ury.api.qris import _apply_provider_update, _log_qris_error

		apply_source = inspect.getsource(_apply_provider_update)
		self.assertIn("_log_qris_error", apply_source)
		self.assertNotIn("frappe.log_error(f\"QRIS incomplete", apply_source)
		log_source = inspect.getsource(_log_qris_error)
		self.assertIn('title="Savor QRIS"', log_source)
		self.assertIn("message=message", log_source)
		self.assertIn("except Exception", log_source)
