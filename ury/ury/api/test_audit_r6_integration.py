# Copyright (c) 2026, Savor and contributors
# For license information, please see license.txt

import os
import signal
import threading
from concurrent.futures import ThreadPoolExecutor

import frappe
import requests
from frappe.database import get_db
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt

from ury.ury.api.audit_r4_fixtures import ensure_audit_fixtures, ensure_stock, make_pos_invoice
from ury.ury.api.menu_stock import reserved_component_demand
from ury.ury.api.qris import (
	cluster_revision,
	create_qris_charge,
	lock_invoice_cluster,
	set_qris_stub_payload,
)


LIVE_SITES = {"savor.gcg.web.id"}


def _disposable_site():
	site = getattr(frappe.local, "site", "") or ""
	if site in LIVE_SITES:
		return False
	return site == "ci.savor.test" or bool(frappe.conf.get("savor_disposable_test"))


def _independent_db():
	return get_db(
		socket=frappe.conf.db_socket,
		host=frappe.conf.db_host,
		port=frappe.conf.db_port,
		user=frappe.conf.db_user or frappe.conf.db_name,
		password=frappe.conf.db_password,
		cur_db_name=frappe.conf.db_name,
	)


def _provider_body(order_id, amount, status="pending", refund_amount=None):
	body = {
		"order_id": order_id,
		"gross_amount": str(int(flt(amount))),
		"transaction_id": f"stub-{order_id}",
		"payment_type": "qris",
		"fraud_status": "accept",
		"transaction_status": status,
		"status_code": "200" if status in {"settlement", "capture", "partial_refund", "chargeback"} else "201",
		"actions": [{"name": "generate-qr-code", "url": "https://example.test/qr"}],
	}
	if refund_amount is not None:
		body["refund_amount"] = str(refund_amount)
	return body


class TestAuditR6Integration(FrappeTestCase):
	def setUp(self):
		super().setUp()
		if not _disposable_site():
			self.skipTest("Tes commit/HTTP R6 hanya dijalankan pada DB uji disposable")
		self.fx = ensure_audit_fixtures()
		self._orig_stub = frappe.conf.get("savor_qris_stub")
		frappe.conf["savor_qris_stub"] = 1
		frappe.cache().set_value("savor_qris_stub_posts", 0)
		frappe.db.set_global("savor_qris_stub_posts", 0)
		self._created = []

	def tearDown(self):
		if not _disposable_site():
			super().tearDown()
			return
		frappe.conf["savor_qris_stub"] = self._orig_stub
		for name in self._created:
			if frappe.db.exists("URY QRIS Payment", {"invoice": name}):
				for payment in frappe.get_all("URY QRIS Payment", filters={"invoice": name}, pluck="name"):
					frappe.delete_doc("URY QRIS Payment", payment, force=1, ignore_permissions=True)
			if frappe.db.exists("POS Invoice", name):
				doc = frappe.get_doc("POS Invoice", name)
				if doc.docstatus == 1:
					try:
						doc.cancel()
					except Exception:
						pass
				if frappe.db.exists("POS Invoice", name):
					frappe.delete_doc("POS Invoice", name, force=1, ignore_permissions=True)
		frappe.db.commit()
		super().tearDown()

	def _invoice(self, qty=1, item=None):
		invoice = make_pos_invoice(self.fx, qty=qty, item=item)
		self._created.append(invoice.name)
		frappe.db.commit()
		return invoice

	def _independent_payment(self, order_id):
		other = _independent_db()
		try:
			rows = other.sql(
				"""
				select status, claim_owner, net_amount, refunded_amount, lookup_health
				from `tabURY QRIS Payment`
				where order_id=%s
				""",
				order_id,
				as_dict=True,
			)
			return rows[0] if rows else None
		finally:
			other.close()

	def test_first_charge_real_commit_finishes_and_is_durable(self):
		invoice = self._invoice()
		amount = invoice.rounded_total or invoice.grand_total

		def _timeout(_signum, _frame):
			raise TimeoutError("QRIS first charge hung during real commit")

		previous = signal.signal(signal.SIGALRM, _timeout)
		signal.alarm(20)
		try:
			charge = create_qris_charge(invoice.name, amount, expected_modified=cluster_revision(invoice))
			frappe.db.commit()
		finally:
			signal.alarm(0)
			signal.signal(signal.SIGALRM, previous)

		self.assertTrue(charge["order_id"])
		row = self._independent_payment(charge["order_id"])
		self.assertIsNotNone(row)
		self.assertIn(row.status, {"Pending", "Initiated", "Unknown"})
		if frappe.db.has_column("URY QRIS Payment", "claim_owner"):
			self.assertTrue(row.claim_owner)
		raw_posts = frappe.db.get_global("savor_qris_stub_posts")
		if isinstance(raw_posts, list):
			raw_posts = raw_posts[0] if raw_posts else 0
		self.assertEqual(int(raw_posts or 0), 1)
		self.assertEqual(
			frappe.db.count("URY QRIS Payment", {"invoice": invoice.name, "channel": "Dynamic"}),
			1,
		)

	def test_retry_and_second_caller_do_not_double_post(self):
		invoice = self._invoice()
		amount = invoice.rounded_total or invoice.grand_total
		first = create_qris_charge(invoice.name, amount, expected_modified=cluster_revision(invoice))
		frappe.db.commit()
		second = create_qris_charge(invoice.name, amount, expected_modified=cluster_revision(invoice))
		frappe.db.commit()
		self.assertEqual(first["order_id"], second["order_id"])
		raw_posts = frappe.db.get_global("savor_qris_stub_posts")
		if isinstance(raw_posts, list):
			raw_posts = raw_posts[0] if raw_posts else 0
		self.assertEqual(int(raw_posts or 0), 1)

	def test_rollback_releases_qris_lock(self):
		invoice = self._invoice()
		lock_invoice_cluster([invoice.name])
		frappe.db.rollback()
		other = _independent_db()
		try:
			acquired = other.sql("select get_lock(%s, 1)", f"savor-qris-{invoice.name}")
			self.assertTrue(acquired and acquired[0] and acquired[0][0])
			other.sql("select release_lock(%s)", f"savor-qris-{invoice.name}")
		finally:
			other.close()

	def test_get_state_does_not_persist_provider_settlement(self):
		invoice = self._invoice()
		amount = invoice.rounded_total or invoice.grand_total
		charge = create_qris_charge(invoice.name, amount, expected_modified=cluster_revision(invoice))
		frappe.db.commit()
		set_qris_stub_payload(charge["order_id"], _provider_body(charge["order_id"], amount, status="settlement"))
		frappe.db.commit()
		from ury.ury.api.qris import get_payment_state, refresh_payment_state

		snapshot = get_payment_state(invoice.name)
		frappe.db.rollback()
		row = self._independent_payment(charge["order_id"])
		self.assertNotEqual(row.status, "Settlement")
		self.assertNotEqual(snapshot["intent_status"], "Settlement")

		refreshed = refresh_payment_state(invoice.name)
		frappe.db.commit()
		row = self._independent_payment(charge["order_id"])
		self.assertEqual(row.status, "Settlement")
		self.assertEqual(refreshed["intent_status"], "Settlement")

	def test_partial_refund_and_timeout_are_durable(self):
		invoice = self._invoice()
		amount = invoice.rounded_total or invoice.grand_total
		charge = create_qris_charge(invoice.name, amount, expected_modified=cluster_revision(invoice))
		frappe.db.commit()
		set_qris_stub_payload(charge["order_id"], _provider_body(charge["order_id"], amount, status="settlement"))
		from ury.ury.api.qris import refresh_payment_state

		refresh_payment_state(invoice.name)
		frappe.db.commit()
		set_qris_stub_payload(
			charge["order_id"],
			_provider_body(charge["order_id"], amount, status="partial_refund", refund_amount=1000),
		)
		state = refresh_payment_state(invoice.name)
		frappe.db.commit()
		row = self._independent_payment(charge["order_id"])
		self.assertEqual(row.status, "PartialRefund")
		self.assertAlmostEqual(flt(row.net_amount), flt(amount) - 1000, places=2)
		self.assertAlmostEqual(flt(state["settled_amount"]), flt(amount) - 1000, places=2)

		set_qris_stub_payload(charge["order_id"], {"force_transient": 1, **_provider_body(charge["order_id"], amount, status="partial_refund", refund_amount=1000)})
		timeout_state = refresh_payment_state(invoice.name)
		frappe.db.commit()
		row = self._independent_payment(charge["order_id"])
		self.assertEqual(row.status, "PartialRefund")
		self.assertFalse(timeout_state["lookup_ok"])

	def test_two_connections_reject_shared_stock_after_snapshot(self):
		warehouse = self.fx.profile.warehouse
		ensure_stock(self.fx.stock_item, warehouse, 1)
		frappe.db.commit()
		site = frappe.local.site
		sites_path = frappe.local.sites_path
		barrier = threading.Barrier(2, timeout=20)
		result = {}

		def competitor():
			frappe.init(site=site, sites_path=sites_path)
			frappe.connect()
			frappe.set_user("Administrator")
			try:
				frappe.db.sql(
					"select name from `tabPOS Invoice` where docstatus=0 and pos_profile=%s",
					self.fx.profile.name,
				)
				frappe.db.sql(
					"select item_code, qty from `tabPOS Invoice Item` where item_code=%s",
					self.fx.stock_item,
				)
				barrier.wait()
				barrier.wait()
				try:
					invoice = make_pos_invoice(self.fx, qty=1, item=self.fx.stock_item)
					result["created"] = invoice.name
					frappe.db.rollback()
				except frappe.ValidationError as exc:
					result["error"] = str(exc)
					frappe.db.rollback()
			finally:
				frappe.db.close()
				frappe.destroy()

		thread = threading.Thread(target=competitor)
		thread.start()
		barrier.wait()
		first = make_pos_invoice(self.fx, qty=1, item=self.fx.stock_item)
		self._created.append(first.name)
		frappe.db.commit()
		barrier.wait()
		thread.join(20)
		self.assertFalse(thread.is_alive())
		self.assertNotIn("created", result)
		self.assertIn("error", result)
		self.assertIn("stok", result["error"].lower())
		reserved = reserved_component_demand(warehouse)
		self.assertGreaterEqual(flt(reserved.get(self.fx.stock_item)), 1)

	def test_stock_rollback_allows_connection_reuse(self):
		warehouse = self.fx.profile.warehouse
		ensure_stock(self.fx.stock_item, warehouse, 1)
		frappe.db.commit()
		first = make_pos_invoice(self.fx, qty=1, item=self.fx.stock_item)
		frappe.db.rollback()
		self.assertFalse(frappe.db.exists("POS Invoice", first.name))
		second = make_pos_invoice(self.fx, qty=1, item=self.fx.stock_item)
		self._created.append(second.name)
		frappe.db.commit()
		self.assertTrue(frappe.db.exists("POS Invoice", second.name))


class TestAuditR6Http(FrappeTestCase):
	def setUp(self):
		super().setUp()
		if not _disposable_site():
			self.skipTest("Tes HTTP R6 hanya dijalankan pada DB uji disposable")
		self.base = (os.environ.get("SAVOR_HTTP_BASE") or "").rstrip("/")
		if not self.base:
			self.skipTest("SAVOR_HTTP_BASE belum diatur")
		self.host = os.environ.get("SAVOR_HTTP_HOST") or "ci.savor.test"
		self.fx = ensure_audit_fixtures()
		frappe.conf["savor_qris_stub"] = 1
		frappe.db.commit()
		self.session = requests.Session()
		self.session.headers.update({"Host": self.host, "Accept": "application/json"})
		login = self.session.post(
			f"{self.base}/api/method/login",
			data={"usr": "Administrator", "pwd": os.environ.get("SAVOR_HTTP_PASSWORD") or "admin"},
			timeout=15,
		)
		self.assertEqual(login.status_code, 200, login.text)
		self._created = []

	def tearDown(self):
		if not _disposable_site():
			super().tearDown()
			return
		for name in self._created:
			if frappe.db.exists("URY QRIS Payment", {"invoice": name}):
				for payment in frappe.get_all("URY QRIS Payment", filters={"invoice": name}, pluck="name"):
					frappe.delete_doc("URY QRIS Payment", payment, force=1, ignore_permissions=True)
			if frappe.db.exists("POS Invoice", name) and frappe.db.get_value("POS Invoice", name, "docstatus") == 0:
				frappe.delete_doc("POS Invoice", name, force=1, ignore_permissions=True)
		if _disposable_site():
			frappe.db.commit()
		super().tearDown()

	def _invoice(self):
		invoice = make_pos_invoice(self.fx)
		self._created.append(invoice.name)
		frappe.db.commit()
		return invoice

	def _post(self, method, payload, timeout=20):
		return self.session.post(
			f"{self.base}/api/method/{method}",
			json=payload,
			timeout=timeout,
		)

	def _get(self, method, params, timeout=20):
		return self.session.get(
			f"{self.base}/api/method/{method}",
			params=params,
			timeout=timeout,
		)

	def _independent_status(self, order_id):
		frappe.db.rollback()
		other = _independent_db()
		try:
			return other.sql(
				"select status, net_amount from `tabURY QRIS Payment` where order_id=%s",
				order_id,
				as_dict=True,
			)
		finally:
			other.close()

	def test_http_first_charge_timeout_and_durable_intent(self):
		invoice = self._invoice()
		amount = invoice.rounded_total or invoice.grand_total
		revision = cluster_revision(invoice)
		response = self._post(
			"ury.ury.api.qris.create_qris_charge",
			{"invoice": invoice.name, "amount": amount, "expected_modified": revision},
			timeout=20,
		)
		self.assertEqual(response.status_code, 200, response.text)
		charge = response.json()["message"]
		rows = self._independent_status(charge["order_id"])
		self.assertTrue(rows)
		self.assertIn(rows[0].status, {"Pending", "Initiated", "Unknown"})
		self.assertEqual(
			frappe.db.count("URY QRIS Payment", {"invoice": invoice.name, "channel": "Dynamic"}),
			1,
		)

	def test_http_concurrent_charge_is_single_intent(self):
		invoice = self._invoice()
		amount = invoice.rounded_total or invoice.grand_total
		revision = cluster_revision(invoice)

		def charge():
			session = requests.Session()
			session.headers.update({"Host": self.host, "Accept": "application/json"})
			login = session.post(
				f"{self.base}/api/method/login",
				data={"usr": "Administrator", "pwd": os.environ.get("SAVOR_HTTP_PASSWORD") or "admin"},
				timeout=15,
			)
			self.assertEqual(login.status_code, 200, login.text)
			return session.post(
				f"{self.base}/api/method/ury.ury.api.qris.create_qris_charge",
				json={"invoice": invoice.name, "amount": amount, "expected_modified": revision},
				timeout=25,
			)

		with ThreadPoolExecutor(max_workers=2) as pool:
			first, second = [future.result() for future in [pool.submit(charge), pool.submit(charge)]]
		self.assertEqual(first.status_code, 200, first.text)
		self.assertEqual(second.status_code, 200, second.text)
		self.assertEqual(first.json()["message"]["order_id"], second.json()["message"]["order_id"])
		frappe.db.rollback()
		other = _independent_db()
		try:
			count = other.sql(
				"""
				select count(*) from `tabURY QRIS Payment`
				where invoice=%s and channel='Dynamic'
				""",
				invoice.name,
			)[0][0]
		finally:
			other.close()
		self.assertEqual(int(count), 1)

	def test_http_polling_settlement_is_durable_and_closes_invoice(self):
		invoice = self._invoice()
		amount = invoice.rounded_total or invoice.grand_total
		charge_response = self._post(
			"ury.ury.api.qris.create_qris_charge",
			{
				"invoice": invoice.name,
				"amount": amount,
				"expected_modified": cluster_revision(invoice),
			},
		)
		self.assertEqual(charge_response.status_code, 200, charge_response.text)
		order_id = charge_response.json()["message"]["order_id"]
		set_qris_stub_payload(order_id, _provider_body(order_id, amount, status="settlement"))
		frappe.db.commit()

		get_response = self._get("ury.ury.api.qris.get_payment_state", {"invoice": invoice.name})
		self.assertEqual(get_response.status_code, 200, get_response.text)
		self.assertNotEqual(get_response.json()["message"]["intent_status"], "Settlement")
		self.assertNotEqual(self._independent_status(order_id)[0].status, "Settlement")

		refresh = self._post("ury.ury.api.qris.refresh_payment_state", {"invoice": invoice.name})
		self.assertEqual(refresh.status_code, 200, refresh.text)
		self.assertEqual(refresh.json()["message"]["intent_status"], "Settlement")
		self.assertEqual(self._independent_status(order_id)[0].status, "Settlement")

		durable = self._get("ury.ury.api.qris.get_payment_state", {"invoice": invoice.name})
		self.assertEqual(durable.json()["message"]["intent_status"], "Settlement")
		preview = self._get("ury.ury.api.bill_charges.get_bill_preview", {"invoice": invoice.name})
		self.assertEqual(preview.status_code, 200, preview.text)
		self.assertAlmostEqual(
			flt(preview.json()["message"]["payable"]),
			flt(durable.json()["message"]["payable"]),
			places=2,
		)

		close = self._post(
			"ury.ury.doctype.ury_order.ury_order.make_invoice",
			{
				"customer": invoice.customer,
				"payments": [{"mode_of_payment": "QRIS", "amount": amount}],
				"cashier": "Administrator",
				"pos_profile": invoice.pos_profile,
				"owner": "Administrator",
				"invoice": invoice.name,
				"expected_modified": durable.json()["message"]["modified"],
			},
		)
		self.assertEqual(close.status_code, 200, close.text)
		frappe.db.rollback()
		self.assertEqual(frappe.db.get_value("POS Invoice", invoice.name, "docstatus"), 1)

	def test_http_get_refresh_is_rejected(self):
		invoice = self._invoice()
		response = self._get("ury.ury.api.qris.refresh_payment_state", {"invoice": invoice.name})
		self.assertIn(response.status_code, {403, 417, 500})

	def test_http_timeout_blocks_submit(self):
		invoice = self._invoice()
		amount = invoice.rounded_total or invoice.grand_total
		charge_response = self._post(
			"ury.ury.api.qris.create_qris_charge",
			{
				"invoice": invoice.name,
				"amount": amount,
				"expected_modified": cluster_revision(invoice),
			},
		)
		self.assertEqual(charge_response.status_code, 200, charge_response.text)
		order_id = charge_response.json()["message"]["order_id"]
		set_qris_stub_payload(order_id, {"force_transient": 1})
		frappe.db.commit()
		refresh = self._post("ury.ury.api.qris.refresh_payment_state", {"invoice": invoice.name})
		self.assertEqual(refresh.status_code, 200, refresh.text)
		self.assertFalse(refresh.json()["message"]["lookup_ok"])
		close = self._post(
			"ury.ury.doctype.ury_order.ury_order.make_invoice",
			{
				"customer": invoice.customer,
				"payments": [{"mode_of_payment": "QRIS", "amount": amount}],
				"cashier": "Administrator",
				"pos_profile": invoice.pos_profile,
				"owner": "Administrator",
				"invoice": invoice.name,
				"expected_modified": cluster_revision(invoice),
			},
		)
		self.assertNotEqual(close.status_code, 200)
		frappe.db.rollback()
		self.assertEqual(frappe.db.get_value("POS Invoice", invoice.name, "docstatus"), 0)
