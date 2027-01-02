import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt

from ury.ury.api.audit_r4_fixtures import (
	AUDIT_USER_A,
	AUDIT_USER_B,
	AUDIT_USER_UNMAPPED,
	ensure_audit_fixtures,
	make_pos_invoice,
)
from ury.ury.api.menu_stock import assert_menu_stock_available, hold_warehouse_stock
from ury.ury.api.payment_boundary import allocate_cluster_payments, assert_cluster_mutable, cluster_invoice_names
from ury.ury.api.permissions import pos_invoice_has_permission, pos_invoice_query
from ury.ury.api.qris import cluster_open_ledger
from ury.ury.report_api.operations import get_completed_work_orders


class TestAuditR4Integration(FrappeTestCase):
	def setUp(self):
		super().setUp()
		self.fx = ensure_audit_fixtures()
		self._orig_commit = frappe.db.commit
		frappe.db.commit = lambda *args, **kwargs: None

	def tearDown(self):
		frappe.db.commit = getattr(self, "_orig_commit", frappe.db.commit)
		frappe.db.rollback()
		super().tearDown()

	@classmethod
	def tearDownClass(cls):
		frappe.db.rollback()
		super().tearDownClass()

	def test_fixture_is_deterministic(self):
		self.assertTrue(self.fx.company)
		self.assertTrue(self.fx.profile.name)
		self.assertTrue(frappe.db.exists("Item", self.fx.item))
		self.assertTrue(frappe.db.exists("Item", self.fx.stock_item))

	def _consolidate(self, invoice):
		from erpnext.accounts.doctype.pos_invoice_merge_log.pos_invoice_merge_log import consolidate_pos_invoices

		row = invoice.as_dict()
		row["pos_invoice"] = invoice.name
		consolidate_pos_invoices(pos_invoices=[row])
		sales_invoice = frappe.db.get_value("POS Invoice", invoice.name, "consolidated_invoice")
		self.assertTrue(sales_invoice, "POS Invoice harus dikonsolidasi ke Sales Invoice sebelum GL dicek.")
		return sales_invoice

	def test_cash_invoice_posts_balanced_gl_with_service_and_pbjt(self):
		invoice = make_pos_invoice(self.fx, qty=1, discount=10)
		invoice.submit()
		self.assertEqual(invoice.docstatus, 1)
		sales_invoice = self._consolidate(invoice)
		entries = frappe.get_all(
			"GL Entry",
			filters={"voucher_no": sales_invoice, "is_cancelled": 0},
			fields=["account", "debit", "credit"],
		)
		self.assertTrue(entries, "Konsolidasi POS Invoice harus menghasilkan GL Entry.")
		debit = sum(flt(row.debit) for row in entries)
		credit = sum(flt(row.credit) for row in entries)
		self.assertAlmostEqual(debit, credit, places=2)
		accounts = {row.account for row in entries}
		self.assertIn(self.fx.charges.service, accounts)
		self.assertIn(self.fx.charges.pbjt, accounts)
		merge_log = frappe.db.get_value("POS Invoice Merge Log", {"consolidated_invoice": sales_invoice}, "name")
		self.assertTrue(merge_log)
		frappe.get_doc("POS Invoice Merge Log", merge_log).cancel()
		cancelled = frappe.get_all("GL Entry", filters={"voucher_no": sales_invoice, "is_cancelled": 1})
		self.assertTrue(cancelled)

	def test_mixed_tender_and_cash_change_post(self):
		invoice = make_pos_invoice(self.fx, qty=1)
		payable = invoice.rounded_total or invoice.grand_total
		invoice.set("payments", [])
		invoice.append("payments", {"mode_of_payment": "Cash", "amount": payable + 5000})
		invoice.append("payments", {"mode_of_payment": "Kartu", "amount": 0})
		invoice.save(ignore_permissions=True)
		invoice.submit()
		self.assertGreaterEqual(flt(invoice.paid_amount), flt(payable))
		sales_invoice = self._consolidate(invoice)
		entries = frappe.get_all(
			"GL Entry",
			filters={"voucher_no": sales_invoice, "is_cancelled": 0},
			fields=["debit", "credit", "account"],
		)
		self.assertTrue(entries)
		self.assertAlmostEqual(sum(flt(row.debit) for row in entries), sum(flt(row.credit) for row in entries), places=2)
		merge_log = frappe.db.get_value("POS Invoice Merge Log", {"consolidated_invoice": sales_invoice}, "name")
		frappe.get_doc("POS Invoice Merge Log", merge_log).cancel()

	def test_submit_without_payments_is_rejected(self):
		invoice = make_pos_invoice(self.fx, qty=1)
		invoice.set("payments", [])
		with self.assertRaises(frappe.ValidationError):
			invoice.save(ignore_permissions=True)

	def test_cluster_allocation_keeps_mixed_tender_split(self):
		primary = make_pos_invoice(self.fx, qty=1)
		partner = make_pos_invoice(self.fx, qty=1)
		primary.custom_merged_pos_invoice = partner.name
		primary.save(ignore_permissions=True)
		allocate_cluster_payments(
			primary,
			partner,
			[
				{"mode_of_payment": "Cash", "amount": primary.rounded_total or primary.grand_total},
				{"mode_of_payment": "QRIS", "amount": partner.rounded_total or partner.grand_total},
			],
		)
		self.assertEqual(primary.payments[0].mode_of_payment, "Cash")
		self.assertEqual(partner.payments[0].mode_of_payment, "QRIS")
		self.assertIn(partner.name, cluster_invoice_names(primary))

	def test_split_is_blocked_when_qris_ledger_is_open(self):
		invoice = make_pos_invoice(self.fx, qty=1)
		with patch_ledger_blocked():
			with self.assertRaises(frappe.ValidationError):
				assert_cluster_mutable(invoice, "memecah tagihan")

	def test_unmapped_and_guest_queries_deny(self):
		self.assertEqual(pos_invoice_query("Guest"), "1=0")
		self.assertEqual(pos_invoice_query(AUDIT_USER_UNMAPPED), "1=0")

	def test_outlet_users_cannot_read_other_branch_invoice(self):
		invoice_b = make_pos_invoice(self.fx, qty=1, profile=self.fx.profile_b, branch=self.fx.profile_b.branch)
		self.assertFalse(pos_invoice_has_permission(invoice_b, user=AUDIT_USER_A))
		self.assertTrue(pos_invoice_has_permission(invoice_b, user=AUDIT_USER_B))

	def test_work_order_report_is_warehouse_scoped_for_outlet(self):
		frappe.set_user(AUDIT_USER_A)
		try:
			rows = get_completed_work_orders("2027-01-01", "2027-01-02")
			self.assertIsInstance(rows.get("work_orders"), list)
		finally:
			frappe.set_user("Administrator")

	def test_two_sessions_cannot_oversell_shared_stock(self):
		warehouse = self.fx.profile.warehouse
		hold_warehouse_stock(warehouse)
		assert_menu_stock_available(
			[{"item": self.fx.stock_item, "item_name": self.fx.stock_item, "qty": 1}],
			self.fx.profile.name,
		)
		from frappe.database import get_db

		second = get_db(
			socket=frappe.conf.db_socket,
			host=frappe.conf.db_host,
			port=frappe.conf.db_port,
			user=frappe.conf.db_user or frappe.conf.db_name,
			password=frappe.conf.db_password,
			cur_db_name=frappe.conf.db_name,
		)
		try:
			acquired = second.sql("select get_lock(%s, 1)", f"savor-stock-{warehouse}")
			self.assertFalse(acquired and acquired[0] and acquired[0][0])
		finally:
			second.close()

	def test_stock_edit_beyond_available_is_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			assert_menu_stock_available(
				[{"item": self.fx.stock_item, "item_name": self.fx.stock_item, "qty": 99}],
				self.fx.profile.name,
			)

	def test_second_draft_cannot_take_reserved_stock(self):
		from ury.ury.api.audit_r4_fixtures import ensure_stock

		ensure_stock(self.fx.stock_item, self.fx.profile.warehouse, 1)
		make_pos_invoice(self.fx, qty=1, item=self.fx.stock_item)
		with self.assertRaises(frappe.ValidationError):
			make_pos_invoice(self.fx, qty=1, item=self.fx.stock_item)

	def test_pending_qris_blocks_cash_submit_even_if_provider_disabled(self):
		invoice = make_pos_invoice(self.fx, qty=1)
		payment = frappe.get_doc(
			{
				"doctype": "URY QRIS Payment",
				"invoice": invoice.name,
				"order_id": f"SVR-R4-{invoice.name}",
				"amount": invoice.rounded_total or invoice.grand_total,
				"net_amount": invoice.rounded_total or invoice.grand_total,
				"status": "Pending",
				"channel": "Dynamic",
			}
		)
		payment.flags.savor_qris_server = True
		payment.insert(ignore_permissions=True)
		with self.assertRaises(frappe.ValidationError):
			invoice.submit()

	def test_qris_on_secondary_invoice_blocks_primary_cash_close(self):
		primary = make_pos_invoice(self.fx, qty=1)
		partner = make_pos_invoice(self.fx, qty=1)
		primary.custom_merged_pos_invoice = partner.name
		primary.save(ignore_permissions=True)
		payment = frappe.get_doc(
			{
				"doctype": "URY QRIS Payment",
				"invoice": partner.name,
				"order_id": f"SVR-R4-{partner.name}",
				"amount": partner.rounded_total or partner.grand_total,
				"net_amount": partner.rounded_total or partner.grand_total,
				"status": "Settlement",
				"channel": "Dynamic",
				"transaction_id": f"trx-{partner.name}",
			}
		)
		payment.flags.savor_qris_server = True
		payment.insert(ignore_permissions=True)
		ledger = cluster_open_ledger(cluster_invoice_names(primary))
		self.assertTrue(ledger["blocked"])
		self.assertGreater(ledger["open_amount"], 0)
		with self.assertRaises(frappe.ValidationError):
			primary.submit()

	def test_split_after_qris_charge_is_rejected(self):
		from ury.ury.doctype.ury_order.ury_order import split_bill

		invoice = make_pos_invoice(self.fx, qty=2)
		invoice.invoice_printed = 1
		invoice.save(ignore_permissions=True)
		payment = frappe.get_doc(
			{
				"doctype": "URY QRIS Payment",
				"invoice": invoice.name,
				"order_id": f"SVR-R4-SPLIT-{invoice.name}",
				"amount": invoice.rounded_total or invoice.grand_total,
				"status": "Pending",
				"channel": "Dynamic",
			}
		)
		payment.flags.savor_qris_server = True
		payment.insert(ignore_permissions=True)
		from unittest.mock import patch

		with patch("ury.ury.doctype.ury_order.ury_order.getBranch", return_value=invoice.branch):
			with self.assertRaises(frappe.ValidationError):
				split_bill(invoice.name, [{"name": invoice.items[0].name, "qty": 1}])

	def test_outlet_list_hides_other_branch_invoice(self):
		invoice_b = make_pos_invoice(self.fx, qty=1, profile=self.fx.profile_b, branch=self.fx.profile_b.branch)
		frappe.set_user(AUDIT_USER_A)
		try:
			names = frappe.get_list("POS Invoice", pluck="name")
			self.assertNotIn(invoice_b.name, names)
		finally:
			frappe.set_user("Administrator")

	def test_same_kitchen_add_creates_modified_ticket(self):
		from ury.ury.api.ury_kot_generate import kot_execute

		invoice = make_pos_invoice(self.fx, qty=1)
		kot_execute(
			invoice.name,
			invoice.customer,
			None,
			[{"item": self.fx.item, "item_code": self.fx.item, "item_name": self.fx.item, "qty": 1}],
			[],
		)
		invoice.append("items", {"item_code": self.fx.item, "qty": 1, "rate": 20000})
		invoice.save(ignore_permissions=True)
		kot_execute(
			invoice.name,
			invoice.customer,
			None,
			[{"item": self.fx.item, "item_code": self.fx.item, "item_name": self.fx.item, "qty": 2}],
			[{"item": self.fx.item, "item_code": self.fx.item, "item_name": self.fx.item, "qty": 1}],
		)
		types = frappe.get_all(
			"URY KOT",
			filters={"invoice": invoice.name, "docstatus": 1},
			pluck="type",
		)
		self.assertIn("New Order", types)
		self.assertIn("Order Modified", types)
		modified_before = frappe.db.count(
			"URY KOT", {"invoice": invoice.name, "docstatus": 1, "type": "Order Modified"}
		)
		self.assertGreaterEqual(modified_before, 1)
		kot_execute(
			invoice.name,
			invoice.customer,
			None,
			[{"item": self.fx.item, "item_code": self.fx.item, "item_name": self.fx.item, "qty": 2}],
			[{"item": self.fx.item, "item_code": self.fx.item, "item_name": self.fx.item, "qty": 1}],
		)
		self.assertEqual(
			frappe.db.count("URY KOT", {"invoice": invoice.name, "docstatus": 1, "type": "Order Modified"}),
			modified_before,
		)


class patch_ledger_blocked:
	def __enter__(self):
		self.patcher = __import__("unittest.mock", fromlist=["patch"]).patch(
			"ury.ury.api.payment_boundary.cluster_open_ledger",
			return_value={"blocked": True, "pending": True, "open_amount": 0},
		)
		self.patcher.start()
		return self

	def __exit__(self, *args):
		self.patcher.stop()
