import unittest
from unittest.mock import patch

import frappe

from ury.ury.api.menu_stock import assert_menu_stock_available, describe_item_stock, get_available_qty


class TestMenuStock(unittest.TestCase):
	@patch("ury.ury.api.menu_stock._default_bom", return_value=None)
	@patch("ury.ury.api.menu_stock.frappe.db.get_value")
	def test_untracked_item_has_no_available_qty(self, mock_get_value, _mock_bom):
		mock_get_value.return_value = 0
		self.assertIsNone(get_available_qty("TEH", "Gudang"))
		info = describe_item_stock("TEH", "Gudang")
		self.assertEqual(info["stock_tracked"], 0)
		self.assertEqual(info["out_of_stock"], 0)

	@patch("ury.ury.api.menu_stock._bin_qty", return_value=2)
	@patch("ury.ury.api.menu_stock.frappe.db.get_value", return_value=1)
	def test_stock_item_reads_bin_qty(self, _mock_get_value, _mock_bin):
		self.assertEqual(get_available_qty("NASI", "Gudang"), 2)
		info = describe_item_stock("NASI", "Gudang")
		self.assertEqual(info["out_of_stock"], 0)

	@patch("ury.ury.api.menu_stock._bin_qty", return_value=0)
	@patch("ury.ury.api.menu_stock.frappe.db.get_value", return_value=1)
	def test_zero_stock_is_out_of_stock(self, _mock_get_value, _mock_bin):
		info = describe_item_stock("NASI", "Gudang")
		self.assertEqual(info["out_of_stock"], 1)

	@patch("ury.ury.api.menu_stock.get_available_qty", return_value=1)
	@patch("ury.ury.api.menu_stock._warehouse_for_profile", return_value="Gudang")
	def test_insufficient_stock_is_rejected(self, _mock_wh, _mock_qty):
		with self.assertRaises(frappe.ValidationError):
			assert_menu_stock_available(
				[{"item": "NASI", "item_name": "Nasi Goreng", "qty": 2}],
				"POS-1",
			)

	@patch("ury.ury.api.menu_stock.get_available_qty", return_value=1)
	@patch("ury.ury.api.menu_stock._warehouse_for_profile", return_value="Gudang")
	def test_existing_qty_is_not_rechecked(self, _mock_wh, _mock_qty):
		assert_menu_stock_available(
			[{"item": "NASI", "item_name": "Nasi Goreng", "qty": 2}],
			"POS-1",
			previous_items=[{"item_code": "NASI", "qty": 2}],
		)
