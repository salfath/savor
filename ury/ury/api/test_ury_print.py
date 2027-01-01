from unittest.mock import patch

import frappe
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from frappe.tests.utils import FrappeTestCase

from ury.ury.api.ury_print import signature_promise


def _test_private_key_pem():
	key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
	return key.private_bytes(
		encoding=serialization.Encoding.PEM,
		format=serialization.PrivateFormat.TraditionalOpenSSL,
		encryption_algorithm=serialization.NoEncryption(),
	)


class TestQZSignaturePromise(FrappeTestCase):
	@patch("ury.ury.api.ury_print.frappe.get_roles")
	@patch("ury.ury.api.ury_print.frappe.session")
	def test_guest_is_rejected(self, mock_session, mock_roles):
		mock_session.user = "Guest"
		mock_roles.return_value = ["Guest"]

		with self.assertRaises(frappe.PermissionError):
			signature_promise(toSign="payload")

	@patch("ury.ury.api.ury_print.frappe.get_roles")
	@patch("ury.ury.api.ury_print.frappe.session")
	def test_role_without_permission_is_rejected(self, mock_session, mock_roles):
		mock_session.user = "akun@savor.test"
		mock_roles.return_value = ["Accounts User"]

		with self.assertRaises(frappe.PermissionError):
			signature_promise(toSign="payload")

	@patch("ury.ury.api.ury_print._get_qz_private_key", return_value=_test_private_key_pem())
	@patch("ury.ury.api.ury_print.frappe.get_roles")
	@patch("ury.ury.api.ury_print.frappe.session")
	def test_cashier_captain_and_manager_can_sign(self, mock_session, mock_roles, mock_key):
		mock_session.user = "staf@savor.test"

		for role in ("URY Cashier", "URY Captain", "URY Manager"):
			mock_roles.return_value = [role]
			signature = signature_promise(toSign="payload-qz")
			self.assertTrue(signature)
			self.assertIsInstance(signature, str)

		self.assertEqual(mock_key.call_count, 3)

	@patch("ury.ury.api.ury_print.frappe.get_roles")
	@patch("ury.ury.api.ury_print.frappe.session")
	def test_empty_payload_is_rejected(self, mock_session, mock_roles):
		mock_session.user = "kasir@savor.test"
		mock_roles.return_value = ["URY Cashier"]

		with self.assertRaises(frappe.ValidationError):
			signature_promise(toSign=None)

		with self.assertRaises(frappe.ValidationError):
			signature_promise(toSign="")
