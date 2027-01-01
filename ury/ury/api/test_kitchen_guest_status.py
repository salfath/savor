import unittest

from ury.ury.api.self_ordering import summarize_kitchen_status


class TestGuestKitchenStatus(unittest.TestCase):
	def test_received_wins_until_kitchen_starts(self):
		self.assertEqual(summarize_kitchen_status(["Received", "Cooked"]), "Received")

	def test_cooked_shows_when_nothing_is_still_received(self):
		self.assertEqual(summarize_kitchen_status(["Cooked", "Served"]), "Cooked")

	def test_served_only_when_every_active_row_is_served(self):
		self.assertEqual(summarize_kitchen_status(["Served", "Cancelled"]), "Served")

	def test_cancelled_only_order_stays_cancelled(self):
		self.assertEqual(summarize_kitchen_status(["Cancelled"]), "Cancelled")
