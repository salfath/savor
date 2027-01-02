import unittest
from unittest.mock import patch

import frappe

from ury.ury.api.menu_stock import (
	_bom_component_qty,
	assert_menu_stock_available,
	component_demand,
	describe_item_stock,
	get_available_qty,
)


class TestMenuStock(unittest.TestCase):
	@patch("ury.ury.api.menu_stock.stock_components", return_value=None)
	def test_untracked_item_has_no_available_qty(self, _mock_components):
		self.assertIsNone(get_available_qty("TEH", "Gudang"))
		info = describe_item_stock("TEH", "Gudang")
		self.assertEqual(info["stock_tracked"], 0)
		self.assertEqual(info["out_of_stock"], 0)

	@patch("ury.ury.api.menu_stock._bin_qty", return_value=2)
	@patch("ury.ury.api.menu_stock.stock_components", return_value={"NASI": 1.0})
	def test_stock_item_reads_bin_qty(self, _mock_components, _mock_bin):
		self.assertEqual(get_available_qty("NASI", "Gudang"), 2)
		info = describe_item_stock("NASI", "Gudang")
		self.assertEqual(info["out_of_stock"], 0)

	@patch("ury.ury.api.menu_stock._bin_qty", return_value=0)
	@patch("ury.ury.api.menu_stock.stock_components", return_value={"NASI": 1.0})
	def test_zero_stock_is_out_of_stock(self, _mock_components, _mock_bin):
		info = describe_item_stock("NASI", "Gudang")
		self.assertEqual(info["out_of_stock"], 1)

	@patch("ury.ury.api.menu_stock.lock_warehouse_stock")
	@patch("ury.ury.api.menu_stock.reserved_component_demand", return_value={})
	@patch("ury.ury.api.menu_stock._bin_qty", return_value=1)
	@patch("ury.ury.api.menu_stock.stock_components", return_value={"NASI": 1.0})
	@patch("ury.ury.api.menu_stock._warehouse_for_profile", return_value="Gudang")
	def test_insufficient_stock_is_rejected(self, _mock_wh, _mock_components, _mock_bin, _mock_reserved, _mock_lock):
		with self.assertRaises(frappe.ValidationError):
			assert_menu_stock_available(
				[{"item": "NASI", "item_name": "Nasi Goreng", "qty": 2}],
				"POS-1",
			)

	@patch("ury.ury.api.menu_stock.lock_warehouse_stock")
	@patch("ury.ury.api.menu_stock.reserved_component_demand", return_value={})
	@patch("ury.ury.api.menu_stock._bin_qty", return_value=10)
	@patch("ury.ury.api.menu_stock.stock_components", return_value={"NASI": 1.0})
	@patch("ury.ury.api.menu_stock._warehouse_for_profile", return_value="Gudang")
	def test_edit_from_eight_to_twelve_is_rejected(self, _mock_wh, _mock_components, _mock_bin, _mock_reserved, _mock_lock):
		with self.assertRaises(frappe.ValidationError):
			assert_menu_stock_available(
				[{"item": "NASI", "item_name": "Nasi Goreng", "qty": 12}],
				"POS-1",
				previous_items=[{"item_code": "NASI", "qty": 8}],
				invoice="INV-1",
			)

	@patch("ury.ury.api.menu_stock.lock_warehouse_stock")
	@patch("ury.ury.api.menu_stock.reserved_component_demand", return_value={})
	@patch("ury.ury.api.menu_stock._bin_qty", return_value=10)
	@patch("ury.ury.api.menu_stock.stock_components", return_value={"NASI": 1.0})
	@patch("ury.ury.api.menu_stock._warehouse_for_profile", return_value="Gudang")
	def test_guest_add_to_existing_draft_is_rejected(self, _mock_wh, _mock_components, _mock_bin, _mock_reserved, _mock_lock):
		from ury.ury.api.menu_stock import combined_order_items

		final_items = combined_order_items(
			[{"item_code": "NASI", "qty": 8}],
			[{"item": "NASI", "item_name": "Nasi Goreng", "qty": 4}],
		)
		with self.assertRaises(frappe.ValidationError):
			assert_menu_stock_available(final_items, "POS-1", invoice="INV-1")

	def test_bom_uom_prefers_stock_qty(self):
		self.assertEqual(_bom_component_qty({"qty": 2, "stock_qty": 0.5, "conversion_factor": 0.25}, 1), 0.5)
		self.assertEqual(_bom_component_qty({"qty": 2, "conversion_factor": 0.25}, 1), 0.5)

	@patch("ury.ury.api.menu_stock.stock_components")
	def test_shared_ingredient_demand_is_aggregated(self, mock_components):
		mock_components.side_effect = lambda code: {"BERAS": 0.2} if code in {"NASI", "MIE"} else None
		demand = component_demand({"NASI": 2, "MIE": 3})
		self.assertEqual(demand["BERAS"], 1.0)

	@patch("ury.ury.api.menu_stock.lock_warehouse_stock")
	@patch("ury.ury.api.menu_stock.reserved_component_demand", return_value={"BERAS": 0.8})
	@patch("ury.ury.api.menu_stock._bin_qty", return_value=1)
	@patch("ury.ury.api.menu_stock.stock_components", return_value={"BERAS": 0.2})
	@patch("ury.ury.api.menu_stock._warehouse_for_profile", return_value="Gudang")
	def test_parallel_orders_cannot_oversell_shared_ingredient(
		self, _mock_wh, _mock_components, _mock_bin, _mock_reserved, _mock_lock
	):
		with self.assertRaises(frappe.ValidationError):
			assert_menu_stock_available(
				[{"item": "NASI", "item_name": "Nasi Goreng", "qty": 2}],
				"POS-1",
			)

	@patch("ury.ury.api.menu_stock.lock_warehouse_stock")
	@patch("ury.ury.api.menu_stock.reserved_component_demand", return_value={})
	@patch("ury.ury.api.menu_stock._bin_qty", return_value=1)
	@patch("ury.ury.api.menu_stock.stock_components", return_value={"BERAS": 0.2})
	@patch("ury.ury.api.menu_stock._warehouse_for_profile", return_value="Gudang")
	def test_cancelled_or_released_order_frees_ingredient(
		self, _mock_wh, _mock_components, _mock_bin, _mock_reserved, _mock_lock
	):
		assert_menu_stock_available(
			[{"item": "NASI", "item_name": "Nasi Goreng", "qty": 2}],
			"POS-1",
		)
