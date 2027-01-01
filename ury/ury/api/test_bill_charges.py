import unittest

from ury.ury.api.bill_charges import charge_breakdown, compute_bill_charges, round_idr
from ury.ury.api.cashier_payment import parse_payments
from ury.ury.api.payment_methods import is_cash_mode, is_qris_mode, payment_label
from ury.ury.api.qris import payment_is_settled, sign_midtrans_payload, verify_midtrans_signature


class TestBillCharges(unittest.TestCase):
	def test_discount_then_service_then_pbjt(self):
		result = compute_bill_charges(100000, 20000, 5, 10)
		self.assertEqual(result["base"], 80000)
		self.assertEqual(result["service_amount"], 4000)
		self.assertEqual(result["pbjt_amount"], 8400)
		self.assertEqual(result["grand_total"], 92400)

	def test_zero_rates_keep_base(self):
		result = compute_bill_charges(51000, 0, 0, 0)
		self.assertEqual(result["service_amount"], 0)
		self.assertEqual(result["pbjt_amount"], 0)
		self.assertEqual(result["grand_total"], 51000)

	def test_round_half_up(self):
		self.assertEqual(round_idr(10.5), 11)

	def test_breakdown_keeps_ppn_apart_from_pbjt(self):
		class Row:
			def __init__(self, description, tax_amount, account_head=""):
				self.description = description
				self.tax_amount = tax_amount
				self.account_head = account_head

		class Doc:
			def __init__(self, taxes):
				self.taxes = taxes

			def get(self, key):
				return self.taxes if key == "taxes" else None

		ppn = charge_breakdown(
			Doc([Row("Tax @ 11.0%", 5610, "VAT - SVR")])
		)
		self.assertEqual(ppn["other_tax_amount"], 5610)
		self.assertEqual(ppn["pbjt_amount"], 0)
		self.assertEqual(ppn["tax_label"], "PPN")

		resto = charge_breakdown(
			Doc(
				[
					Row("Service", 2500),
					Row("PBJT", 5250),
				]
			)
		)
		self.assertEqual(resto["service_amount"], 2500)
		self.assertEqual(resto["pbjt_amount"], 5250)
		self.assertEqual(resto["tax_label"], "PBJT")


class TestPaymentHelpers(unittest.TestCase):
	def test_labels_and_modes(self):
		self.assertEqual(payment_label("Cash"), "Tunai")
		self.assertEqual(payment_label("Kartu"), "Kartu")
		self.assertTrue(is_cash_mode("Cash"))
		self.assertTrue(is_qris_mode("QRIS"))
		self.assertFalse(is_cash_mode("QRIS"))

	def test_parse_payments_skips_zero(self):
		rows = parse_payments(
			[
				{"mode_of_payment": "Cash", "amount": 0},
				{"mode_of_payment": "QRIS", "amount": 25000},
			]
		)
		self.assertEqual(len(rows), 1)
		self.assertEqual(rows[0]["mode_of_payment"], "QRIS")


class TestMidtransSignature(unittest.TestCase):
	def test_signature_roundtrip(self):
		signature = sign_midtrans_payload("SVR-1", "200", "15000.00", "server-secret")
		payload = {
			"order_id": "SVR-1",
			"status_code": "200",
			"gross_amount": "15000.00",
			"signature_key": signature,
		}
		self.assertTrue(verify_midtrans_signature(payload, "server-secret"))
		self.assertFalse(verify_midtrans_signature(payload, "other-secret"))

	def test_settlement_requires_accept_and_status_200(self):
		self.assertTrue(
			payment_is_settled(
				{
					"status_code": "200",
					"fraud_status": "accept",
					"transaction_status": "settlement",
				}
			)
		)
		self.assertFalse(
			payment_is_settled(
				{
					"status_code": "200",
					"fraud_status": "accept",
					"transaction_status": "pending",
				}
			)
		)
		self.assertFalse(
			payment_is_settled(
				{
					"status_code": "201",
					"fraud_status": "accept",
					"transaction_status": "settlement",
				}
			)
		)
