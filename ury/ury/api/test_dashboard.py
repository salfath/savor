from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from ury.ury.api.dashboard import (
	get_dashboard_summary,
	get_recent_transactions,
)


class TestManagerDashboard(FrappeTestCase):
	def setUp(self):
		super().setUp()
		self.branch_patch = patch("ury.ury.api.access.user_branches", return_value=["Cabang A"])
		self.central_patch = patch("ury.ury.api.access.is_central_user", return_value=False)
		self.branch_patch.start()
		self.central_patch.start()
		self.addCleanup(self.branch_patch.stop)
		self.addCleanup(self.central_patch.stop)

	def _staff(self, mock_session, mock_roles, user="manager@savor.test", roles=None):
		mock_session.user = user
		mock_roles.return_value = roles or ["URY Manager"]

	@patch("ury.ury.api.dashboard.frappe.get_roles")
	@patch("ury.ury.api.dashboard.frappe.session")
	def test_guest_is_rejected(self, mock_session, mock_roles):
		mock_session.user = "Guest"
		mock_roles.return_value = ["Guest"]

		with self.assertRaises(frappe.PermissionError):
			get_dashboard_summary(branch="Cabang A")

		with self.assertRaises(frappe.PermissionError):
			get_recent_transactions(branch="Cabang A")

	@patch("ury.ury.api.dashboard._total_menu_items", return_value=12)
	@patch("ury.ury.api.dashboard._active_cashiers", return_value=1)
	@patch("ury.ury.api.dashboard._pending_kitchen_orders", return_value=0)
	@patch("ury.ury.api.dashboard._table_counts", return_value=(1, 4))
	@patch("ury.ury.api.dashboard.frappe.db.sql")
	@patch("ury.ury.api.dashboard.frappe.db.exists", return_value=True)
	@patch("ury.ury.api.dashboard.frappe.get_roles")
	@patch("ury.ury.api.dashboard.frappe.session")
	def test_branch_summary_reads_paid_invoices_instead_of_stub_zero(
		self,
		mock_session,
		mock_roles,
		mock_exists,
		mock_sql,
		mock_tables,
		mock_kitchen,
		mock_cashiers,
		mock_menu,
	):
		self._staff(mock_session, mock_roles)
		mock_sql.return_value = [frappe._dict({"total_invoices": 2, "grand_total": 88000.0})]

		result = get_dashboard_summary(branch="Cabang A")

		self.assertEqual(result["today_sales"], 88000.0)
		self.assertEqual(result["today_orders"], 2)
		self.assertEqual(result["avg_order_value"], 44000.0)
		sql_kwargs = mock_sql.call_args
		self.assertEqual(sql_kwargs[0][1]["branch"], "Cabang A")

	@patch("ury.ury.api.dashboard._total_menu_items", return_value=12)
	@patch("ury.ury.api.dashboard._active_cashiers", return_value=2)
	@patch("ury.ury.api.dashboard._pending_kitchen_orders", return_value=3)
	@patch("ury.ury.api.dashboard._table_counts", return_value=(4, 10))
	@patch("ury.ury.api.dashboard._sales_summary", return_value=(150000, 5))
	@patch("ury.ury.api.dashboard.frappe.get_roles")
	@patch("ury.ury.api.dashboard.frappe.session")
	def test_branch_summary_uses_live_totals(
		self,
		mock_session,
		mock_roles,
		mock_sales,
		mock_tables,
		mock_kitchen,
		mock_cashiers,
		mock_menu,
	):
		self._staff(mock_session, mock_roles)

		result = get_dashboard_summary(branch="Cabang A")

		mock_sales.assert_called_once_with("Cabang A")
		mock_tables.assert_called_once_with("Cabang A")
		self.assertEqual(result["today_sales"], 150000)
		self.assertEqual(result["today_orders"], 5)
		self.assertEqual(result["avg_order_value"], 30000)
		self.assertEqual(result["occupied_tables"], 4)
		self.assertEqual(result["total_tables"], 10)
		self.assertEqual(result["pending_kitchen_orders"], 3)
		self.assertEqual(result["active_cashiers"], 2)
		self.assertEqual(result["total_menu_items"], 12)
		self.assertNotEqual(result["today_sales"], 0)

	@patch("ury.ury.api.dashboard._total_menu_items", return_value=20)
	@patch("ury.ury.api.dashboard._active_cashiers", return_value=3)
	@patch("ury.ury.api.dashboard._pending_kitchen_orders", return_value=1)
	@patch("ury.ury.api.dashboard._table_counts", return_value=(6, 14))
	@patch("ury.ury.api.dashboard._sales_summary", return_value=(220000, 8))
	@patch("ury.ury.api.dashboard.frappe.get_roles")
	@patch("ury.ury.api.dashboard.frappe.session")
	def test_all_branch_summary_uses_unfiltered_aggregate(
		self,
		mock_session,
		mock_roles,
		mock_sales,
		mock_tables,
		mock_kitchen,
		mock_cashiers,
		mock_menu,
	):
		self._staff(mock_session, mock_roles, user="Administrator", roles=["System Manager"])
		self.central_patch.stop()
		central = patch("ury.ury.api.access.is_central_user", return_value=True)
		central.start()
		self.addCleanup(central.stop)

		for branch in (None, "all"):
			mock_sales.reset_mock()
			result = get_dashboard_summary(branch=branch)
			mock_sales.assert_called_once_with(None)
			self.assertEqual(result["today_sales"], 220000)
			self.assertEqual(result["today_orders"], 8)
			self.assertEqual(result["avg_order_value"], 27500)

	@patch("ury.ury.api.dashboard.frappe.get_all")
	@patch("ury.ury.api.dashboard.frappe.db.exists", return_value=True)
	@patch("ury.ury.api.dashboard.frappe.get_roles")
	@patch("ury.ury.api.dashboard.frappe.session")
	def test_recent_transactions_filter_by_branch(
		self, mock_session, mock_roles, mock_exists, mock_get_all
	):
		self._staff(mock_session, mock_roles)
		mock_get_all.return_value = [
			frappe._dict(
				{
					"name": "INV-A-1",
					"customer": "Tamu A",
					"posting_date": "2027-01-01",
					"posting_time": "12:00:00",
					"grand_total": 50000,
					"status": "Paid",
					"order_type": "Dine In",
					"restaurant_table": "T1",
					"cashier": "kasir-a",
				}
			)
		]

		result = get_recent_transactions(branch="Cabang A", limit=10)

		self.assertEqual(len(result), 1)
		self.assertEqual(result[0]["name"], "INV-A-1")
		called_filters = mock_get_all.call_args.kwargs["filters"]
		self.assertEqual(called_filters["branch"], "Cabang A")
		self.assertNotEqual(called_filters.get("branch"), "Cabang B")

	@patch("ury.ury.api.dashboard.frappe.get_all")
	@patch("ury.ury.api.dashboard.frappe.db.exists", return_value=True)
	@patch("ury.ury.api.dashboard.frappe.get_roles")
	@patch("ury.ury.api.dashboard.frappe.session")
	def test_recent_transactions_all_branch_omits_branch_filter(
		self, mock_session, mock_roles, mock_exists, mock_get_all
	):
		self._staff(mock_session, mock_roles, user="Administrator", roles=["System Manager"])
		self.central_patch.stop()
		central = patch("ury.ury.api.access.is_central_user", return_value=True)
		central.start()
		self.addCleanup(central.stop)
		mock_get_all.return_value = []

		get_recent_transactions(branch="all", limit=10)

		called_filters = mock_get_all.call_args.kwargs["filters"]
		self.assertNotIn("branch", called_filters)
