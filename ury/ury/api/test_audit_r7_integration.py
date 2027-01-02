# Copyright (c) 2026, Savor and contributors
# For license information, please see license.txt

import os

import frappe
import requests
from frappe.database import get_db
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt

from ury.ury.api.audit_r4_fixtures import ensure_audit_fixtures, make_pos_invoice
from ury.ury.api.qris import cluster_revision, set_qris_stub_payload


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


class TestAuditR7Http(FrappeTestCase):
	def setUp(self):
		super().setUp()
		if not _disposable_site():
			self.skipTest("Tes HTTP R7 hanya dijalankan pada DB uji disposable")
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

	def _independent_row(self, order_id=None, invoice=None):
		frappe.db.rollback()
		other = _independent_db()
		try:
			if order_id:
				rows = other.sql(
					"""
					select status, net_amount, lookup_health
					from `tabURY QRIS Payment`
					where order_id=%s
					""",
					order_id,
					as_dict=True,
				)
				return rows[0] if rows else None
			return other.sql(
				"select docstatus from `tabPOS Invoice` where name=%s",
				invoice,
				as_dict=True,
			)[0]
		finally:
			other.close()

	def _persist_settlement(self):
		invoice = self._invoice()
		amount = invoice.rounded_total or invoice.grand_total
		charge = self._post(
			"ury.ury.api.qris.create_qris_charge",
			{
				"invoice": invoice.name,
				"amount": amount,
				"expected_modified": cluster_revision(invoice),
			},
		)
		self.assertEqual(charge.status_code, 200, charge.text)
		order_id = charge.json()["message"]["order_id"]
		set_qris_stub_payload(order_id, _provider_body(order_id, amount, status="settlement"))
		frappe.db.commit()
		refresh = self._post("ury.ury.api.qris.refresh_payment_state", {"invoice": invoice.name})
		self.assertEqual(refresh.status_code, 200, refresh.text)
		self.assertEqual(refresh.json()["message"]["intent_status"], "Settlement", refresh.text)
		self.assertTrue(refresh.json()["message"]["lookup_ok"], refresh.text)
		row = self._independent_row(order_id=order_id)
		self.assertEqual(row.status, "Settlement")
		return invoice, amount, order_id

	def _assert_submit_blocked(self, invoice, amount, expected_modified):
		close = self._post(
			"ury.ury.doctype.ury_order.ury_order.make_invoice",
			{
				"customer": invoice.customer,
				"payments": [{"mode_of_payment": "QRIS", "amount": amount}],
				"cashier": "Administrator",
				"pos_profile": invoice.pos_profile,
				"owner": "Administrator",
				"invoice": invoice.name,
				"expected_modified": expected_modified,
			},
		)
		self.assertNotEqual(close.status_code, 200, close.text)
		self.assertIn("Status QRIS belum pasti", close.text)
		self.assertEqual(int(self._independent_row(invoice=invoice.name).docstatus), 0)

	def _assert_cached_settlement_fail_closed(self, stub_payload, expected_health):
		invoice, amount, order_id = self._persist_settlement()
		set_qris_stub_payload(order_id, stub_payload(order_id, amount))
		frappe.db.commit()
		refresh = self._post("ury.ury.api.qris.refresh_payment_state", {"invoice": invoice.name})
		self.assertEqual(refresh.status_code, 200, refresh.text)
		self.assertFalse(refresh.json()["message"]["lookup_ok"])
		row = self._independent_row(order_id=order_id)
		self.assertEqual(row.status, "Settlement")
		self.assertEqual(row.lookup_health, expected_health)
		self.assertAlmostEqual(flt(row.net_amount), flt(amount), places=2)
		self._assert_submit_blocked(invoice, amount, refresh.json()["message"]["modified"])
		return invoice, amount, order_id

	def test_http_settlement_then_not_found_blocks_submit(self):
		self._assert_cached_settlement_fail_closed(lambda order_id, amount: {"force_not_found": 1}, "not_found")

	def test_http_settlement_then_incomplete_payload_blocks_submit(self):
		self._assert_cached_settlement_fail_closed(
			lambda order_id, amount: {
				"order_id": order_id,
				"transaction_status": "settlement",
				"gross_amount": str(int(flt(amount))),
				"payment_type": "qris",
				"transaction_id": "",
				"status_code": "200",
				"fraud_status": "accept",
			},
			"invalid",
		)

	def test_http_settlement_then_order_mismatch_blocks_submit(self):
		self._assert_cached_settlement_fail_closed(
			lambda order_id, amount: {**_provider_body(order_id, amount, status="settlement"), "order_id": "SVR-OTHER"},
			"invalid",
		)

	def test_http_settlement_then_amount_mismatch_blocks_submit(self):
		self._assert_cached_settlement_fail_closed(
			lambda order_id, amount: {
				**_provider_body(order_id, amount, status="settlement"),
				"gross_amount": str(int(flt(amount)) + 5000),
			},
			"invalid",
		)

	def test_http_settlement_then_invalid_transition_blocks_submit(self):
		self._assert_cached_settlement_fail_closed(
			lambda order_id, amount: _provider_body(order_id, amount, status="pending"),
			"invalid",
		)

	def test_http_settlement_then_timeout_blocks_submit_without_overwriting_money(self):
		invoice, amount, order_id = self._assert_cached_settlement_fail_closed(
			lambda order_id, amount: {
				"force_transient": 1,
				**_provider_body(order_id, amount, status="settlement"),
			},
			"transient",
		)
		row = self._independent_row(order_id=order_id)
		self.assertEqual(row.status, "Settlement")
		self.assertAlmostEqual(flt(row.net_amount), flt(amount), places=2)

	def test_http_valid_provider_recovers_lookup_and_allows_submit(self):
		invoice, amount, order_id = self._persist_settlement()
		set_qris_stub_payload(order_id, {"force_not_found": 1})
		frappe.db.commit()
		failed = self._post("ury.ury.api.qris.refresh_payment_state", {"invoice": invoice.name})
		self.assertFalse(failed.json()["message"]["lookup_ok"])
		self._assert_submit_blocked(invoice, amount, failed.json()["message"]["modified"])

		set_qris_stub_payload(order_id, {"force_not_found": 0, **_provider_body(order_id, amount, status="settlement")})
		frappe.db.commit()
		recovered = self._post("ury.ury.api.qris.refresh_payment_state", {"invoice": invoice.name})
		self.assertEqual(recovered.status_code, 200, recovered.text)
		self.assertTrue(recovered.json()["message"]["lookup_ok"])
		self.assertEqual(recovered.json()["message"]["intent_status"], "Settlement")
		close = self._post(
			"ury.ury.doctype.ury_order.ury_order.make_invoice",
			{
				"customer": invoice.customer,
				"payments": [{"mode_of_payment": "QRIS", "amount": amount}],
				"cashier": "Administrator",
				"pos_profile": invoice.pos_profile,
				"owner": "Administrator",
				"invoice": invoice.name,
				"expected_modified": recovered.json()["message"]["modified"],
			},
		)
		self.assertEqual(close.status_code, 200, close.text)
		self.assertEqual(int(self._independent_row(invoice=invoice.name).docstatus), 1)
