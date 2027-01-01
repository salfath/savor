import unittest
from unittest.mock import MagicMock, patch

import frappe

from ury.ury.api.kitchen_status import all_active_items_served, set_kot_item_status


class TestKitchenStatus(unittest.TestCase):
	def test_all_active_items_served_ignores_cancelled(self):
		kot = frappe._dict(
			kot_items=[
				frappe._dict(kitchen_status="Served"),
				frappe._dict(kitchen_status="Cancelled"),
			]
		)
		self.assertTrue(all_active_items_served(kot))

	def test_received_item_is_not_fully_served(self):
		kot = frappe._dict(kot_items=[frappe._dict(kitchen_status="Received")])
		self.assertFalse(all_active_items_served(kot))

	@patch("ury.ury.api.kitchen_status.frappe.request", None)
	@patch("ury.ury.api.kitchen_status.frappe.session")
	def test_guest_cannot_update_item_status(self, mock_session):
		mock_session.user = "Guest"
		kot = MagicMock()
		kot.branch = "Cabang A"
		with patch("ury.ury.api.kitchen_status.frappe.get_doc", return_value=kot):
			with self.assertRaises(frappe.PermissionError):
				set_kot_item_status("KOT-1", "ROW-1", "Cooked")
