import unittest
from unittest.mock import patch

import frappe

from ury.ury.api.bill_mode import (
	PAY_LATER,
	PAY_NOW,
	invoice_requires_payment_before_kitchen,
	normalize_bill_mode,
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
