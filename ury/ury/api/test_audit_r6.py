# Copyright (c) 2026, Savor and contributors
# For license information, please see license.txt

import inspect
import unittest

import frappe
from frappe.utils import CallbackManager

from ury.ury.api.bill_charges import get_bill_preview
from ury.ury.api.menu_stock import reserved_component_demand
from ury.ury.api.qris import (
	_lock_invoice,
	_release_qris_lock_after_commit,
	create_qris_charge,
	get_payment_state,
	get_qris_status,
	persist_qris_intent_boundary,
	refresh_payment_state,
)


class TestAuditR6Contracts(unittest.TestCase):
	def test_commit_callback_does_not_reenqueue_itself(self):
		source = inspect.getsource(_release_qris_lock_after_commit)
		self.assertNotIn("after_commit.add", source)
		self.assertIn("savor_qris_keep_lock", source)

		callbacks = CallbackManager()
		frappe.flags.savor_qris_keep_lock = True
		callbacks.add(lambda: _release_qris_lock_after_commit("savor-qris-test"))
		callbacks.run()
		self.assertFalse(callbacks._functions)
		frappe.flags.savor_qris_keep_lock = False

	def test_first_charge_commits_without_in_test_bypass(self):
		source = inspect.getsource(create_qris_charge)
		self.assertNotIn("in_test", source)
		self.assertIn("persist_qris_intent_boundary", source)
		persist = inspect.getsource(persist_qris_intent_boundary)
		self.assertIn("frappe.db.commit()", persist)
		self.assertIn("_rebind_held_qris_locks", persist)

	def test_lock_order_takes_advisory_lock_before_row_lock(self):
		source = inspect.getsource(_lock_invoice)
		self.assertLess(source.find("get_lock"), source.find("for update"))

	def test_payment_state_get_is_read_only(self):
		source = inspect.getsource(get_payment_state)
		self.assertNotIn("_refresh_from_midtrans", source)
		self.assertNotIn("refresh_cluster_from_provider", source)
		self.assertIn('methods=["GET"]', source)
		refresh = inspect.getsource(refresh_payment_state)
		self.assertIn("refresh_cluster_from_provider", refresh)
		self.assertIn('methods=["POST"]', refresh)
		cluster = inspect.getsource(__import__("ury.ury.api.qris", fromlist=["refresh_cluster_from_provider"]).refresh_cluster_from_provider)
		self.assertIn('lookup != "ok"', cluster)
		self.assertIn("not applied", cluster)

	def test_qris_status_is_post_only(self):
		self.assertEqual(getattr(get_qris_status, "allow_guest", False), False)
		self.assertIn('methods=["POST"]', inspect.getsource(get_qris_status))
		methods = getattr(frappe, "allowed_http_methods_for_whitelisted_func", {}).get(get_qris_status)
		if methods:
			self.assertEqual(set(methods), {"POST"})

	def test_reservation_child_rows_use_locking_read(self):
		source = inspect.getsource(reserved_component_demand)
		self.assertIn("tabPOS Invoice Item", source)
		self.assertIn("for update", source)
		self.assertNotIn('frappe.get_all(\n\t\t\t"POS Invoice Item"', source)

	def test_preview_exposes_cluster_payable(self):
		source = inspect.getsource(get_bill_preview)
		self.assertIn("cluster_payable_total", source)
		self.assertIn('"payable"', source)
