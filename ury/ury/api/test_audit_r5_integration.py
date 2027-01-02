from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt

from ury.ury.api.audit_r4_fixtures import ensure_audit_fixtures, ensure_stock, make_pos_invoice
from ury.ury.api.bill_charges import _charge_account
from ury.ury.api.bill_mode import invoice_kitchen_complete
from ury.ury.api.menu_stock import hold_warehouse_stock, unlock_warehouse_stock
from ury.ury.api.payment_boundary import cluster_invoice_names
from ury.ury.api.qris import (
	MidtransNotFound,
	MidtransTransient,
	_claim_charge,
	cluster_revision,
	create_qris_charge,
	reconcile_qris_invoice,
	refresh_payment_state,
)
from ury.ury.api.ury_kot_generate import kot_execute
from ury.ury.doctype.ury_order.ury_order import make_invoice


PROVIDER_PENDING = {
	"transaction_status": "pending",
	"status_code": "201",
	"fraud_status": "accept",
	"payment_type": "qris",
	"actions": [{"name": "generate-qr-code", "url": "https://example.test/qr"}],
}


def _provider_body(order_id, amount, status="pending", transaction_id="trx-r5", refund_amount=None):
	body = {
		"order_id": order_id,
		"gross_amount": str(int(flt(amount))),
		"transaction_id": transaction_id,
		"payment_type": "qris",
		"fraud_status": "accept",
		"transaction_status": status,
		"status_code": "200" if status in {"settlement", "capture", "partial_refund", "chargeback"} else "201",
		"actions": [{"name": "generate-qr-code", "url": "https://example.test/qr"}],
	}
	if refund_amount is not None:
		body["refund_amount"] = str(refund_amount)
	return body


class TestAuditR5Integration(FrappeTestCase):
	def setUp(self):
		super().setUp()
		self.fx = ensure_audit_fixtures()
		self._orig_commit = frappe.db.commit
		frappe.db.commit = lambda *args, **kwargs: None

	def tearDown(self):
		frappe.db.commit = self._orig_commit
		frappe.db.rollback()
		super().tearDown()

	def _require_qris_status(self, status):
		options = (frappe.get_meta("URY QRIS Payment").get_field("status").options or "").split("\n")
		if status not in options:
			self.skipTest(f"Schema QRIS belum memuat status {status}")

	def _insert_qris(self, invoice, status, amount=None, transaction_id=None, net_amount=None):
		self._require_qris_status(status)
		amount = amount if amount is not None else (invoice.rounded_total or invoice.grand_total)
		doc = frappe.get_doc(
			{
				"doctype": "URY QRIS Payment",
				"invoice": invoice.name,
				"order_id": f"SVR-R5-{invoice.name}-{status}-{frappe.generate_hash(length=6)}",
				"amount": amount,
				"net_amount": net_amount if net_amount is not None else amount,
				"status": status,
				"channel": "Dynamic",
				"transaction_id": transaction_id,
			}
		)
		doc.flags.savor_qris_server = True
		doc.insert(ignore_permissions=True)
		return doc

	def _consolidate(self, invoice):
		from erpnext.accounts.doctype.pos_invoice_merge_log.pos_invoice_merge_log import consolidate_pos_invoices

		row = invoice.as_dict()
		row["pos_invoice"] = invoice.name
		consolidate_pos_invoices(pos_invoices=[row])
		sales_invoice = frappe.db.get_value("POS Invoice", invoice.name, "consolidated_invoice")
		self.assertTrue(sales_invoice)
		return sales_invoice

	def test_charge_from_secondary_reuses_cluster_intent(self):
		self._require_qris_status("Initiated")
		primary = make_pos_invoice(self.fx, qty=1)
		partner = make_pos_invoice(self.fx, qty=1)
		primary.custom_merged_pos_invoice = partner.name
		primary.save(ignore_permissions=True)
		amount = (primary.rounded_total or primary.grand_total) + (partner.rounded_total or partner.grand_total)

		def fake_request(method, path, payload=None):
			order_id = (payload or {}).get("transaction_details", {}).get("order_id") or path.split("/")[2]
			if method == "POST" and path == "/v2/charge":
				return _provider_body(payload["transaction_details"]["order_id"], amount)
			if method == "GET":
				return _provider_body(order_id, amount)
			raise AssertionError(path)

		with patch("ury.ury.api.qris.midtrans_enabled", return_value=True), patch(
			"ury.ury.api.qris._request_midtrans", side_effect=fake_request
		):
			first = create_qris_charge(primary.name, amount, expected_modified=cluster_revision(primary))
			second = create_qris_charge(partner.name, amount, expected_modified=cluster_revision(partner))
		self.assertEqual(first["order_id"], second["order_id"])
		self.assertEqual(
			frappe.db.count("URY QRIS Payment", {"invoice": ["in", cluster_invoice_names(primary)], "channel": "Dynamic"}),
			1,
		)

	def test_funded_and_pending_cluster_cannot_submit(self):
		primary = make_pos_invoice(self.fx, qty=1)
		partner = make_pos_invoice(self.fx, qty=1)
		primary.custom_merged_pos_invoice = partner.name
		primary.save(ignore_permissions=True)
		self._insert_qris(primary, "Settlement", transaction_id=f"trx-{primary.name}")
		self._insert_qris(partner, "Pending")
		with self.assertRaises(frappe.ValidationError):
			primary.submit()

	def test_not_found_retry_rejects_changed_amount(self):
		self._require_qris_status("Initiated")
		invoice = make_pos_invoice(self.fx, qty=1)
		amount = invoice.rounded_total or invoice.grand_total
		pending = self._insert_qris(invoice, "Initiated", amount=amount)
		pending.qr_url = None
		pending.flags.savor_qris_server = True
		pending.save(ignore_permissions=True)

		with patch("ury.ury.api.qris.midtrans_enabled", return_value=True), patch(
			"ury.ury.api.qris._refresh_from_midtrans", return_value=(pending, False, "not_found")
		):
			with self.assertRaises(frappe.ValidationError):
				create_qris_charge(invoice.name, flt(amount) - 1000, expected_modified=cluster_revision(invoice))

	def test_reconcile_from_secondary_closes_cluster_intent(self):
		self._require_qris_status("Reconciled")
		primary = make_pos_invoice(self.fx, qty=1)
		partner = make_pos_invoice(self.fx, qty=1)
		primary.custom_merged_pos_invoice = partner.name
		primary.save(ignore_permissions=True)
		payment = self._insert_qris(primary, "Pending")

		def fake_request(method, path, payload=None):
			if method == "POST" and path.endswith("/cancel"):
				return {"status_code": "200"}
			if method == "GET":
				return _provider_body(payment.order_id, payment.amount, status="cancel", transaction_id="trx-cancel")
			raise MidtransNotFound("missing")

		with patch("ury.ury.api.qris.midtrans_enabled", return_value=True), patch(
			"ury.ury.api.qris._request_midtrans", side_effect=fake_request
		):
			state = reconcile_qris_invoice(partner.name)
		payment.reload()
		self.assertIn(payment.status, {"Cancel", "Reconciled"})
		self.assertFalse(state["open_ledger"]["pending"])

	def test_first_claim_and_post_create_charge(self):
		self._require_qris_status("Initiated")
		invoice = make_pos_invoice(self.fx, qty=1)
		amount = invoice.rounded_total or invoice.grand_total
		posts = []

		def fake_request(method, path, payload=None):
			if method == "POST" and path == "/v2/charge":
				posts.append(payload["transaction_details"]["order_id"])
				return _provider_body(payload["transaction_details"]["order_id"], amount)
			if method == "GET":
				raise MidtransNotFound("missing")
			raise AssertionError(path)

		with patch("ury.ury.api.qris.midtrans_enabled", return_value=True), patch(
			"ury.ury.api.qris._request_midtrans", side_effect=fake_request
		):
			charge = create_qris_charge(invoice.name, amount, expected_modified=cluster_revision(invoice))
		self.assertEqual(len(posts), 1)
		self.assertEqual(charge["order_id"], posts[0])
		owner = frappe.db.get_value("URY QRIS Payment", {"order_id": charge["order_id"]}, "claim_owner")
		if frappe.db.has_column("URY QRIS Payment", "claim_owner"):
			self.assertTrue(owner)

	def test_timeout_after_settlement_keeps_funded_status(self):
		invoice = make_pos_invoice(self.fx, qty=1)
		payment = self._insert_qris(invoice, "Settlement", transaction_id=f"trx-{invoice.name}")
		with patch("ury.ury.api.qris.midtrans_enabled", return_value=True), patch(
			"ury.ury.api.qris._request_midtrans", side_effect=MidtransTransient("timeout")
		):
			state = refresh_payment_state(invoice.name)
		payment.reload()
		self.assertEqual(payment.status, "Settlement")
		self.assertFalse(state["lookup_ok"])
		self.assertGreater(state["settled_amount"], 0)

	def test_second_partial_refund_updates_net_with_same_identity(self):
		invoice = make_pos_invoice(self.fx, qty=1)
		amount = invoice.rounded_total or invoice.grand_total
		payment = self._insert_qris(
			invoice,
			"PartialRefund",
			amount=amount,
			transaction_id=f"trx-{invoice.name}",
			net_amount=flt(amount) - 1000,
		)
		if frappe.db.has_column("URY QRIS Payment", "refunded_amount"):
			payment.refunded_amount = 1000
			payment.flags.savor_qris_server = True
			payment.save(ignore_permissions=True)

		def fake_request(method, path, payload=None):
			return _provider_body(
				payment.order_id,
				amount,
				status="partial_refund",
				transaction_id=payment.transaction_id,
				refund_amount=3000,
			)

		with patch("ury.ury.api.qris.midtrans_enabled", return_value=True), patch(
			"ury.ury.api.qris._request_midtrans", side_effect=fake_request
		):
			state = refresh_payment_state(invoice.name)
		payment.reload()
		self.assertEqual(payment.status, "PartialRefund")
		self.assertAlmostEqual(flt(payment.net_amount), flt(amount) - 3000, places=2)
		self.assertAlmostEqual(state["settled_amount"], flt(amount) - 3000, places=2)

	def test_chargeback_zero_net_reconciles(self):
		invoice = make_pos_invoice(self.fx, qty=1)
		payment = self._insert_qris(
			invoice,
			"Chargeback",
			transaction_id=f"trx-{invoice.name}",
			net_amount=0,
		)
		with patch("ury.ury.api.qris.midtrans_enabled", return_value=False):
			reconcile_qris_invoice(invoice.name)
		payment.reload()
		self.assertEqual(payment.status, "Reconciled")

	def test_retry_initial_kot_does_not_duplicate(self):
		invoice = make_pos_invoice(self.fx, qty=1)
		kot_execute(invoice.name, invoice.customer, None, [], [])
		first = frappe.db.count("URY KOT", {"invoice": invoice.name, "docstatus": 1})
		self.assertGreaterEqual(first, 1)
		kot_execute(invoice.name, invoice.customer, None, [], [])
		self.assertEqual(frappe.db.count("URY KOT", {"invoice": invoice.name, "docstatus": 1}), first)
		self.assertIn(
			"New Order",
			frappe.get_all("URY KOT", filters={"invoice": invoice.name, "docstatus": 1}, pluck="type"),
		)

	def test_quantity_cycle_creates_new_revision_event(self):
		invoice = make_pos_invoice(self.fx, qty=1)
		kot_execute(invoice.name, invoice.customer, None, [], [])
		for qty in (2, 1, 2):
			invoice.items[0].qty = qty
			invoice.save(ignore_permissions=True)
			kot_execute(invoice.name, invoice.customer, None, [], [])
		self.assertTrue(invoice_kitchen_complete(invoice))
		if frappe.db.table_exists("URY Kitchen Event") and frappe.db.has_column("URY Kitchen Event", "revision"):
			revisions = set(
				frappe.get_all("URY Kitchen Event", filters={"invoice": invoice.name}, pluck="revision")
			)
			self.assertGreaterEqual(len(revisions), 4)

	def test_removed_production_items_require_cancel_coverage(self):
		invoice = make_pos_invoice(self.fx, qty=1)
		kot_execute(invoice.name, invoice.customer, None, [], [])
		invoice.items = []
		invoice.append("items", {"item_code": self.fx.stock_item, "qty": 1, "rate": 15000})
		invoice.save(ignore_permissions=True)
		self.assertFalse(invoice_kitchen_complete(invoice))
		kot_execute(invoice.name, invoice.customer, None, [], [])
		self.assertTrue(invoice_kitchen_complete(invoice) or not invoice.items)

	def test_pay_now_unpaid_direct_kot_is_rejected(self):
		invoice = make_pos_invoice(self.fx, qty=1)
		invoice.custom_bill_mode = "Pay Now"
		invoice.save(ignore_permissions=True)
		with self.assertRaises(frappe.ValidationError):
			kot_execute(invoice.name, invoice.customer, None, [], [])

	def test_lock_reentry_and_release_allows_second_connection(self):
		warehouse = self.fx.profile.warehouse
		first = hold_warehouse_stock(warehouse)
		second = hold_warehouse_stock(warehouse)
		self.assertEqual(first, second)
		unlock_warehouse_stock(first)
		from frappe.database import get_db

		other = get_db(
			socket=frappe.conf.db_socket,
			host=frappe.conf.db_host,
			port=frappe.conf.db_port,
			user=frappe.conf.db_user or frappe.conf.db_name,
			password=frappe.conf.db_password,
			cur_db_name=frappe.conf.db_name,
		)
		try:
			acquired = other.sql("select get_lock(%s, 1)", first)
			self.assertTrue(acquired and acquired[0] and acquired[0][0])
			other.sql("select release_lock(%s)", first)
		finally:
			other.close()

	def test_two_sessions_compete_for_shared_stock(self):
		site = getattr(frappe.local, "site", "") or ""
		if site != "ci.savor.test" and not frappe.conf.get("savor_disposable_test"):
			self.skipTest("Tes commit stok hanya dijalankan pada DB uji disposable")
		ensure_stock(self.fx.stock_item, self.fx.profile.warehouse, 1)
		first = make_pos_invoice(self.fx, qty=1, item=self.fx.stock_item)
		# The second reservation must observe the first draft after this request commits.
		self._orig_commit()
		try:
			with self.assertRaises(frappe.ValidationError):
				make_pos_invoice(self.fx, qty=1, item=self.fx.stock_item)
		finally:
			if frappe.db.exists("POS Invoice", first.name):
				frappe.delete_doc("POS Invoice", first.name, force=1, ignore_permissions=True)
			restaurant = frappe.db.get_value("URY Restaurant", {"company": self.fx.company}, "name")
			if restaurant:
				frappe.db.set_value(
					"URY Restaurant",
					restaurant,
					{
						"service_charge_percent": 0,
						"pbjt_percent": 0,
						"service_charge_account": "Service Charge - SVR",
						"pbjt_account": "PBJT - SVR",
					},
				)
			self._orig_commit()

	def test_mixed_tender_posts_exact_cash_and_card_amounts(self):
		invoice = make_pos_invoice(self.fx, qty=1)
		payable = flt(invoice.rounded_total or invoice.grand_total)
		cash = flt(int(payable // 2) or 1)
		card = payable - cash
		self.assertGreater(cash, 0)
		self.assertGreater(card, 0)
		invoice.set("payments", [])
		invoice.append("payments", {"mode_of_payment": "Cash", "amount": cash + 5000})
		invoice.append("payments", {"mode_of_payment": "Kartu", "amount": card})
		invoice.save(ignore_permissions=True)
		invoice.submit()
		self.assertAlmostEqual(flt(invoice.change_amount), 5000, places=2)
		sales_invoice = self._consolidate(invoice)
		payments = {
			row.mode_of_payment: flt(row.amount)
			for row in frappe.get_all(
				"Sales Invoice Payment",
				filters={"parent": sales_invoice},
				fields=["mode_of_payment", "amount"],
			)
		}
		self.assertAlmostEqual(payments.get("Cash", 0), cash + 5000, places=2)
		self.assertAlmostEqual(payments.get("Kartu", 0), card, places=2)
		entries = frappe.get_all(
			"GL Entry",
			filters={"voucher_no": sales_invoice, "is_cancelled": 0},
			fields=["account", "debit", "credit"],
		)
		self.assertAlmostEqual(sum(flt(row.debit) for row in entries), sum(flt(row.credit) for row in entries), places=2)
		service_credit = sum(flt(row.credit) for row in entries if row.account == self.fx.charges.service)
		pbjt_credit = sum(flt(row.credit) for row in entries if row.account == self.fx.charges.pbjt)
		self.assertGreater(service_credit, 0)
		self.assertGreater(pbjt_credit, 0)
		merge_log = frappe.db.get_value("POS Invoice Merge Log", {"consolidated_invoice": sales_invoice}, "name")
		frappe.get_doc("POS Invoice Merge Log", merge_log).cancel()
		self.assertTrue(frappe.get_all("GL Entry", filters={"voucher_no": sales_invoice, "is_cancelled": 1}))

	def test_merged_invoices_post_and_reverse(self):
		primary = make_pos_invoice(self.fx, qty=1)
		partner = make_pos_invoice(self.fx, qty=1)
		primary.custom_merged_pos_invoice = partner.name
		payable = flt(primary.rounded_total or primary.grand_total) + flt(partner.rounded_total or partner.grand_total)
		primary.set("payments", [])
		primary.append("payments", {"mode_of_payment": "Cash", "amount": payable})
		primary.save(ignore_permissions=True)
		primary.submit()
		partner.reload()
		self.assertEqual(partner.docstatus, 1)
		from erpnext.accounts.doctype.pos_invoice_merge_log.pos_invoice_merge_log import consolidate_pos_invoices

		rows = []
		for invoice in (primary, partner):
			row = invoice.as_dict()
			row["pos_invoice"] = invoice.name
			rows.append(row)
		consolidate_pos_invoices(pos_invoices=rows)
		sales_invoice = frappe.db.get_value("POS Invoice", primary.name, "consolidated_invoice")
		self.assertTrue(sales_invoice)
		entries = frappe.get_all(
			"GL Entry",
			filters={"voucher_no": sales_invoice, "is_cancelled": 0},
			fields=["debit", "credit"],
		)
		self.assertAlmostEqual(sum(flt(row.debit) for row in entries), sum(flt(row.credit) for row in entries), places=2)
		merge_log = frappe.db.get_value("POS Invoice Merge Log", {"consolidated_invoice": sales_invoice}, "name")
		frappe.get_doc("POS Invoice Merge Log", merge_log).cancel()

	def test_pbjt_expense_account_is_rejected(self):
		expense = frappe.db.get_value(
			"Account",
			{"company": self.fx.company, "root_type": "Expense", "is_group": 0},
			"name",
		)
		self.assertTrue(expense)
		with self.assertRaises(frappe.ValidationError):
			_charge_account(
				{"company": self.fx.company, "pbjt_account": expense},
				"pbjt_account",
			)

	def test_cluster_revision_mismatch_blocks_submit(self):
		invoice = make_pos_invoice(self.fx, qty=1)
		with patch("ury.ury.doctype.ury_order.ury_order.getBranch", return_value=invoice.branch):
			with self.assertRaises(frappe.ValidationError):
				make_invoice(
					invoice.customer,
					[{"mode_of_payment": "Cash", "amount": invoice.rounded_total or invoice.grand_total}],
					"Administrator",
					invoice.pos_profile,
					"Administrator",
					invoice=invoice.name,
					expected_modified="stale-revision",
				)

	def test_partner_submit_failure_rolls_back_cluster(self):
		primary = make_pos_invoice(self.fx, qty=1)
		partner = make_pos_invoice(self.fx, qty=1)
		primary.custom_merged_pos_invoice = partner.name
		payable = flt(primary.rounded_total or primary.grand_total) + flt(partner.rounded_total or partner.grand_total)
		primary.set("payments", [])
		primary.append("payments", {"mode_of_payment": "Cash", "amount": payable})
		primary.save(ignore_permissions=True)
		original_submit = frappe.model.document.Document.submit

		def fail_partner(self, *args, **kwargs):
			if self.doctype == "POS Invoice" and self.name == partner.name:
				raise frappe.ValidationError("partner gagal")
			return original_submit(self, *args, **kwargs)

		frappe.db.savepoint("r5_partner_submit")
		try:
			with patch("frappe.model.document.Document.submit", autospec=True, side_effect=fail_partner):
				with self.assertRaises(frappe.ValidationError):
					primary.submit()
		finally:
			# Mirror HTTP request rollback after a failed cluster submit.
			frappe.db.rollback(save_point="r5_partner_submit")
		primary.reload()
		partner.reload()
		self.assertEqual(primary.docstatus, 0)
		self.assertEqual(partner.docstatus, 0)
		self.assertEqual(frappe.db.get_value("POS Invoice", primary.name, "docstatus"), 0)
		self.assertEqual(frappe.db.get_value("POS Invoice", partner.name, "docstatus"), 0)
