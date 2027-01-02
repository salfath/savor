import unittest
from unittest.mock import MagicMock, patch

import frappe

from ury.ury.api.bill_mode import (
	PAY_LATER,
	PAY_NOW,
	fire_pending_kot_after_payment,
	invoice_requires_payment_before_kitchen,
	normalize_bill_mode,
	retry_pending_kitchen_tickets,
)


class TestBillMode(unittest.TestCase):
	def test_normalize_pay_now_aliases(self):
		self.assertEqual(normalize_bill_mode("Pay Now"), PAY_NOW)
		self.assertEqual(normalize_bill_mode("Closed Bill"), PAY_NOW)
		self.assertEqual(normalize_bill_mode("Bayar Langsung"), PAY_NOW)

	def test_normalize_defaults_to_pay_later(self):
		self.assertEqual(normalize_bill_mode(None), PAY_LATER)
		self.assertEqual(normalize_bill_mode("Open Bill"), PAY_LATER)
		self.assertEqual(normalize_bill_mode("Pay Later"), PAY_LATER)

	def test_pay_now_invoice_waits_for_payment(self):
		invoice = frappe._dict(custom_bill_mode="Pay Now", pos_profile="POS-1")
		self.assertTrue(invoice_requires_payment_before_kitchen(invoice))

	@patch("ury.ury.api.bill_mode.get_bill_mode", return_value=PAY_LATER)
	def test_pay_later_invoice_goes_to_kitchen_immediately(self, _mock_mode):
		invoice = frappe._dict(custom_bill_mode=None, pos_profile="POS-1")
		self.assertFalse(invoice_requires_payment_before_kitchen(invoice))


class TestPendingKitchenTicket(unittest.TestCase):
	@patch("ury.ury.api.bill_mode.invoice_requires_payment_before_kitchen", return_value=True)
	@patch("ury.ury.api.bill_mode.create_paid_invoice_kot", side_effect=Exception("printer dapur mati"))
	@patch("ury.ury.api.bill_mode._upsert_pending_ticket")
	def test_failed_kot_is_persisted_for_retry(self, mock_upsert, _create, _pay_now):
		invoice = MagicMock()
		invoice.name = "INV-1"
		fire_pending_kot_after_payment(invoice)
		mock_upsert.assert_called_once()
		self.assertEqual(mock_upsert.call_args.args[0], "INV-1")

	@patch("ury.ury.api.bill_mode.invoice_kitchen_complete", return_value=True)
	@patch("ury.ury.api.bill_mode._upsert_pending_ticket")
	def test_existing_kot_is_not_created_twice(self, mock_upsert, _complete):
		from ury.ury.api.bill_mode import create_paid_invoice_kot

		invoice = MagicMock()
		invoice.name = "INV-1"
		invoice.items = [MagicMock()]
		self.assertTrue(create_paid_invoice_kot(invoice))
		mock_upsert.assert_called_with("INV-1", done=True)

	@patch("ury.ury.api.bill_mode._claim_pending_ticket", return_value=True)
	@patch("ury.ury.api.bill_mode.frappe")
	@patch("ury.ury.api.bill_mode.create_missing_production_kots")
	def test_retry_recovers_pending_ticket(self, mock_create, mock_frappe, _claim):
		mock_frappe.db.exists.side_effect = lambda doctype, name=None: True
		mock_frappe.get_all.return_value = [frappe._dict({"name": "PKT-1", "invoice": "INV-1", "attempts": 1})]
		invoice = MagicMock()
		invoice.docstatus = 1
		invoice.name = "INV-1"
		mock_frappe.get_doc.return_value = invoice
		retry_pending_kitchen_tickets()
		mock_create.assert_called_once_with(invoice)

	@patch("ury.ury.api.bill_mode.invoice_kitchen_complete", side_effect=[False, False])
	@patch("ury.ury.api.bill_mode._upsert_pending_ticket")
	def test_one_production_kot_is_not_complete(self, mock_upsert, _complete):
		from ury.ury.api.bill_mode import create_missing_production_kots

		invoice = MagicMock()
		invoice.name = "INV-1"
		invoice.customer = "Tamu"
		invoice.restaurant_table = "T1"
		invoice.items = [MagicMock(item_code="NASI", item_name="Nasi", qty=1, comment="")]
		invoice.get.return_value = None
		with patch("ury.ury.api.ury_kot_generate.kot_execute"):
			with self.assertRaises(frappe.ValidationError):
				create_missing_production_kots(invoice)
		mock_upsert.assert_not_called()
