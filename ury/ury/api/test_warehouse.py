import unittest

from ury.ury.api.warehouse import classify_stock


class TestWarehouseStock(unittest.TestCase):
	def test_empty_stock_is_habis(self):
		self.assertEqual(classify_stock(0), "habis")
		self.assertEqual(classify_stock(-1), "habis")

	def test_low_stock_matches_old_sedikit_band(self):
		self.assertEqual(classify_stock(1), "sedikit")
		self.assertEqual(classify_stock(10), "sedikit")

	def test_stock_above_ten_is_cukup(self):
		self.assertEqual(classify_stock(11), "cukup")
