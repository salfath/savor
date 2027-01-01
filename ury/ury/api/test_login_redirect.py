import unittest
from types import SimpleNamespace
from unittest.mock import patch

from ury.ury.login_redirect import guest_login_location


class TestGuestLoginRedirect(unittest.TestCase):
	def test_captain_path_is_preserved(self):
		request = SimpleNamespace(path="/pos/order", query_string=b"")
		with patch("ury.ury.login_redirect.frappe.local", SimpleNamespace(request=request)):
			location = guest_login_location("/pos", ("/pos",))
		self.assertEqual(location, "/login?redirect-to=/pos/order")

	def test_captain_table_path_is_preserved(self):
		request = SimpleNamespace(path="/pos/order/table/MD-01", query_string=b"")
		with patch("ury.ury.login_redirect.frappe.local", SimpleNamespace(request=request)):
			location = guest_login_location("/pos", ("/pos",))
		self.assertEqual(location, "/login?redirect-to=/pos/order/table/MD-01")

	def test_mosaic_unit_path_is_encoded(self):
		request = SimpleNamespace(path="/mosaic/Kitchen - Savor", query_string=b"")
		with patch("ury.ury.login_redirect.frappe.local", SimpleNamespace(request=request)):
			location = guest_login_location("/mosaic", ("/mosaic",))
		self.assertEqual(location, "/login?redirect-to=/mosaic/Kitchen%20-%20Savor")

	def test_unrelated_path_falls_back(self):
		request = SimpleNamespace(path="/ury", query_string=b"")
		with patch("ury.ury.login_redirect.frappe.local", SimpleNamespace(request=request)):
			location = guest_login_location("/pos", ("/pos",))
		self.assertEqual(location, "/login?redirect-to=/pos")

	def test_query_string_stays_inside_redirect(self):
		request = SimpleNamespace(path="/pos/order", query_string=b"table=MD-01")
		with patch("ury.ury.login_redirect.frappe.local", SimpleNamespace(request=request)):
			location = guest_login_location("/pos", ("/pos",))
		self.assertEqual(location, "/login?redirect-to=/pos/order?table=MD-01")

	def test_ampersand_in_query_stays_encoded(self):
		request = SimpleNamespace(path="/pos/order", query_string=b"table=MD-01&from=kitchen")
		with patch("ury.ury.login_redirect.frappe.local", SimpleNamespace(request=request)):
			location = guest_login_location("/pos", ("/pos",))
		self.assertEqual(location, "/login?redirect-to=/pos/order?table=MD-01%26from=kitchen")
