# Copyright (c) 2026, Savor and contributors
# For license information, please see license.txt
#
# QRIS kasir. Server Key Midtrans hanya dibaca dari site_config, tidak dari
# klien dan tidak dari repo. Tamu tidak memanggil modul ini.

import hashlib
import json
from base64 import b64encode

import frappe
import requests
from frappe import _
from frappe.utils import flt

from ury.ury.api.access import CASHIER_ROLES, assert_invoice_access, require_roles
from ury.ury.api.payment_methods import is_qris_mode

SETTLED_STATUSES = {"settlement", "capture"}
FAILED_STATUSES = {"expire", "cancel", "deny", "refund", "partial_refund", "chargeback"}
AMOUNT_TOLERANCE = 0.5


def _require_cashier():
	require_roles(CASHIER_ROLES, _("Hanya kasir yang dapat memproses QRIS"))


def _midtrans_server_key():
	return (frappe.conf.get("midtrans_server_key") or "").strip()


def midtrans_enabled():
	return bool(_midtrans_server_key())


def _midtrans_base_url():
	if frappe.conf.get("midtrans_is_production"):
		return "https://api.midtrans.com"
	return "https://api.sandbox.midtrans.com"


def _auth_header():
	token = b64encode(f"{_midtrans_server_key()}:".encode("utf-8")).decode("ascii")
	return {
		"Accept": "application/json",
		"Content-Type": "application/json",
		"Authorization": f"Basic {token}",
	}


def sign_midtrans_payload(order_id, status_code, gross_amount, server_key):
	raw = f"{order_id}{status_code}{gross_amount}{server_key}"
	return hashlib.sha512(raw.encode("utf-8")).hexdigest()


def verify_midtrans_signature(payload, server_key):
	expected = sign_midtrans_payload(
		payload.get("order_id") or "",
		payload.get("status_code") or "",
		payload.get("gross_amount") or "",
		server_key,
	)
	received = (payload.get("signature_key") or "").strip().lower()
	return bool(received) and received == expected


def amounts_match(left, right):
	return abs(flt(left) - flt(right)) <= AMOUNT_TOLERANCE


def payment_is_settled(payload):
	status = (payload.get("transaction_status") or "").lower()
	fraud = (payload.get("fraud_status") or "accept").lower()
	status_code = str(payload.get("status_code") or "")
	return status_code == "200" and fraud == "accept" and status in SETTLED_STATUSES


def provider_is_qris(payload):
	payment_type = (payload.get("payment_type") or "").lower()
	return payment_type in {"qris", "gopay"}


TERMINAL_STATUSES = {"Expire", "Cancel", "Deny"}
ALLOWED_TRANSITIONS = {
	"Pending": {"Pending", "Settlement", "Expire", "Cancel", "Deny"},
	"Settlement": {"Settlement", "Cancel"},
	"Expire": {"Expire"},
	"Cancel": {"Cancel"},
	"Deny": {"Deny"},
}


def payload_is_complete(payload):
	required = ("order_id", "transaction_status", "gross_amount", "payment_type", "transaction_id")
	return all(payload.get(field) not in (None, "") for field in required)


def can_transition(current, next_status):
	return next_status in ALLOWED_TRANSITIONS.get(current or "Pending", set())


def _normalize_status(payload):
	status = (payload.get("transaction_status") or "").lower()
	if payment_is_settled(payload):
		return "Settlement"
	if status == "pending":
		return "Pending"
	if status == "expire":
		return "Expire"
	if status in {"cancel", "refund", "partial_refund", "chargeback"}:
		return "Cancel"
	if status == "deny":
		return "Deny"
	return "Pending"


def _request_midtrans(method, path, payload=None):
	url = f"{_midtrans_base_url()}{path}"
	response = requests.request(
		method,
		url,
		headers=_auth_header(),
		data=json.dumps(payload) if payload is not None else None,
		timeout=20,
	)
	try:
		body = response.json()
	except ValueError:
		body = {"status_message": response.text}
	if response.status_code >= 400:
		frappe.log_error(f"Midtrans {method} {path} failed: {body}", "Savor QRIS")
		frappe.throw(_("QRIS dinamis gagal diproses. Coba lagi sebelum menutup tagihan."))
	return body


def _qr_url(body):
	for action in body.get("actions") or []:
		if action.get("name") == "generate-qr-code" and action.get("url"):
			return action.get("url")
	transaction_id = body.get("transaction_id")
	if transaction_id:
		return f"{_midtrans_base_url()}/v2/qris/{transaction_id}/qr-code"
	return None


def _save_qris_payment(doc):
	if not doc.transaction_id:
		doc.transaction_id = None
	if doc.transaction_id:
		_assert_unique_transaction(doc, doc.transaction_id)
	doc.flags.savor_qris_server = True
	if doc.is_new():
		doc.insert(ignore_permissions=True)
	else:
		doc.save(ignore_permissions=True)
	return doc


def _invoice_payable_total(invoice_doc):
	payable = flt(invoice_doc.rounded_total or invoice_doc.grand_total)
	merged = invoice_doc.get("custom_merged_pos_invoice")
	if merged and frappe.db.exists("POS Invoice", merged):
		target = frappe.db.get_value(
			"POS Invoice",
			merged,
			["rounded_total", "grand_total"],
			as_dict=True,
		)
		payable += flt((target or {}).get("rounded_total") or (target or {}).get("grand_total"))
	return payable


def authorized_qris_amount(invoice_doc, requested):
	amount = flt(requested)
	if amount <= 0:
		frappe.throw(_("Jumlah QRIS harus lebih dari nol"))
	payable = _invoice_payable_total(invoice_doc)
	if amount - payable > AMOUNT_TOLERANCE:
		frappe.throw(_("Jumlah QRIS tidak boleh melebihi total tagihan yang diotorisasi."))
	return amount


def settlement_covers_qris(settled, required):
	"""Return True only when settled funds match the QRIS tender exactly."""
	settled = flt(settled)
	required = flt(required)
	if settled <= 0 or required <= 0:
		return False
	if settled - required > AMOUNT_TOLERANCE:
		frappe.throw(
			_("QRIS settlement melebihi jumlah tagihan. Rekonsiliasi dulu sebelum menutup.")
		)
	return amounts_match(settled, required)


def _charge_payload(doc):
	return {
		"name": doc.name,
		"order_id": doc.order_id,
		"amount": doc.amount,
		"status": doc.status,
		"qr_url": doc.qr_url,
		"qr_string": doc.qr_string,
	}


def _lock_invoice(invoice):
	frappe.db.sql("select name from `tabPOS Invoice` where name=%s for update", invoice)


def _pending_dynamic(invoice):
	if not frappe.db.table_exists("URY QRIS Payment"):
		return None
	rows = frappe.get_all(
		"URY QRIS Payment",
		filters={"invoice": invoice, "channel": "Dynamic", "status": "Pending"},
		fields=["name"],
		order_by="creation desc",
		limit=1,
	)
	if not rows:
		return None
	return frappe.get_doc("URY QRIS Payment", rows[0].name)


def active_dynamic_intent(invoice):
	if not frappe.db.table_exists("URY QRIS Payment"):
		return None
	rows = frappe.get_all(
		"URY QRIS Payment",
		filters={"invoice": invoice, "channel": "Dynamic", "status": ["in", ["Pending", "Settlement"]]},
		fields=["name", "status", "amount", "order_id", "transaction_id"],
		order_by="creation desc",
		limit=1,
	)
	return rows[0] if rows else None


def _settled_dynamic(invoice):
	if not frappe.db.table_exists("URY QRIS Payment"):
		return None
	rows = frappe.get_all(
		"URY QRIS Payment",
		filters={"invoice": invoice, "channel": "Dynamic", "status": "Settlement"},
		fields=["name"],
		order_by="creation desc",
		limit=1,
	)
	if not rows:
		return None
	return frappe.get_doc("URY QRIS Payment", rows[0].name)


def _assert_unique_transaction(doc, transaction_id):
	if not transaction_id:
		return
	current_name = doc.name if isinstance(getattr(doc, "name", None), str) else ""
	existing = frappe.db.get_value(
		"URY QRIS Payment",
		{"transaction_id": transaction_id, "name": ["!=", current_name]},
		"name",
	)
	if existing:
		frappe.throw(_("ID transaksi QRIS sudah dipakai pada intent lain."))


def _apply_provider_update(doc, payload):
	"""Apply an authoritative provider payload. Incomplete or stale events are ignored."""
	if not payload_is_complete(payload):
		frappe.log_error(f"QRIS incomplete provider payload for {doc.order_id}: {payload}", "Savor QRIS")
		return doc, False
	if payload.get("order_id") != doc.order_id:
		frappe.log_error(f"QRIS order mismatch for {doc.order_id}: {payload}", "Savor QRIS")
		return doc, False
	if not provider_is_qris(payload):
		frappe.log_error(f"QRIS provider mismatch for {doc.order_id}: {payload}", "Savor QRIS")
		return doc, False
	if not amounts_match(payload.get("gross_amount"), doc.amount):
		frappe.log_error(
			f"QRIS amount mismatch for {doc.order_id}: intent {doc.amount}, provider {payload.get('gross_amount')}",
			"Savor QRIS",
		)
		return doc, False

	next_status = _normalize_status(payload)
	if not can_transition(doc.status, next_status):
		frappe.log_error(
			f"QRIS stale transition {doc.status} -> {next_status} for {doc.order_id}",
			"Savor QRIS",
		)
		return doc, False

	if doc.status == next_status and (doc.transaction_id or "") == (payload.get("transaction_id") or ""):
		return doc, True

	_assert_unique_transaction(doc, payload.get("transaction_id"))
	doc.status = next_status
	doc.transaction_id = payload.get("transaction_id")
	_save_qris_payment(doc)
	if next_status == "Cancel" and doc.status == "Cancel":
		frappe.log_error(
			f"QRIS {doc.order_id} dibatalkan atau direfund. Rekonsiliasi sebelum mengubah tagihan.",
			"Savor QRIS",
		)
	return doc, True


@frappe.whitelist()
def get_qris_capability():
	_require_cashier()
	enabled = midtrans_enabled()
	return {
		"dynamic_enabled": enabled,
		"static_fallback": not enabled,
	}


def _preview_payable(invoice_doc, additional_discount=None):
	from ury.ury.api.bill_charges import apply_restaurant_charges

	if additional_discount not in (None, ""):
		invoice_doc.additional_discount_percentage = flt(additional_discount)
	apply_restaurant_charges(invoice_doc)
	invoice_doc.calculate_taxes_and_totals()
	return _invoice_payable_total(invoice_doc)


def _stable_order_id(invoice, amount):
	attempt = frappe.db.count(
		"URY QRIS Payment",
		{"invoice": invoice, "channel": "Dynamic"},
	)
	digest = hashlib.sha1(f"{invoice}:{int(round(flt(amount)))}:{attempt}".encode("utf-8")).hexdigest()[:16]
	return f"SVR-{digest}"


@frappe.whitelist()
def create_qris_charge(invoice, amount, additional_discount=None):
	_require_cashier()
	assert_invoice_access(invoice)
	if not midtrans_enabled():
		frappe.throw(_("QRIS dinamis belum diatur. Konfirmasi QRIS statis setelah tamu membayar."))

	_lock_invoice(invoice)
	invoice_doc = frappe.get_doc("POS Invoice", invoice)
	if invoice_doc.docstatus != 0:
		frappe.throw(_("Tagihan ini sudah ditutup"))

	payable = _preview_payable(invoice_doc, additional_discount)
	amount = flt(amount)
	if amount <= 0:
		frappe.throw(_("Jumlah QRIS harus lebih dari nol"))
	if amount - payable > AMOUNT_TOLERANCE:
		frappe.throw(_("Jumlah QRIS tidak boleh melebihi total tagihan yang diotorisasi."))

	settled = _settled_dynamic(invoice_doc.name)
	if settled:
		if amounts_match(settled.amount, amount):
			return _charge_payload(settled)
		frappe.throw(_("QRIS tagihan ini sudah lunas. Rekonsiliasi dulu sebelum membuat charge baru."))

	pending = _pending_dynamic(invoice_doc.name)
	if pending:
		if pending.order_id:
			pending, _applied = _refresh_from_midtrans(pending)
		if pending.status == "Settlement" and amounts_match(pending.amount, amount):
			return _charge_payload(pending)
		if pending.status == "Pending" and amounts_match(pending.amount, amount):
			if pending.qr_url or pending.qr_string:
				return _charge_payload(pending)
			return _charge_provider(pending)
		if pending.status == "Pending":
			frappe.throw(_("Masih ada QRIS dinamis yang berjalan untuk tagihan ini. Tunggu atau batalkan dulu."))

	order_id = _stable_order_id(invoice_doc.name, amount)
	doc = frappe.get_doc(
		{
			"doctype": "URY QRIS Payment",
			"invoice": invoice_doc.name,
			"order_id": order_id,
			"amount": amount,
			"status": "Pending",
			"channel": "Dynamic",
		}
	)
	_save_qris_payment(doc)
	if not getattr(frappe.flags, "in_test", False):
		frappe.db.commit()
	return _charge_provider(doc)


def _charge_provider(doc):
	try:
		body = _request_midtrans(
			"POST",
			"/v2/charge",
			{
				"payment_type": "qris",
				"transaction_details": {
					"order_id": doc.order_id,
					"gross_amount": int(round(flt(doc.amount))),
				},
				"qris": {"acquirer": "gopay"},
			},
		)
	except Exception:
		# Intent already persisted. A lost response is recovered by status lookup.
		try:
			doc, _applied = _refresh_from_midtrans(doc)
			return _charge_payload(doc)
		except Exception:
			raise

	if body.get("order_id") and body.get("order_id") != doc.order_id:
		frappe.throw(_("Order QRIS dari penyedia tidak sesuai intent."))
	paid = body.get("gross_amount")
	if paid not in (None, "") and not amounts_match(paid, doc.amount):
		frappe.throw(_("Nominal QRIS dari penyedia tidak sesuai tagihan."))

	doc.qr_url = _qr_url(body)
	doc.qr_string = body.get("qr_string")
	if payload_is_complete(body):
		doc, _applied = _apply_provider_update(doc, body)
	else:
		_save_qris_payment(doc)
		try:
			doc, _applied = _refresh_from_midtrans(doc)
		except Exception:
			pass
	return _charge_payload(doc)


def _refresh_from_midtrans(doc):
	body = _request_midtrans("GET", f"/v2/{doc.order_id}/status")
	return _apply_provider_update(doc, body)


@frappe.whitelist()
def get_qris_status(order_id):
	_require_cashier()
	if not order_id:
		frappe.throw(_("Order QRIS wajib diisi"))
	if not frappe.db.exists("URY QRIS Payment", {"order_id": order_id}):
		frappe.throw(_("Transaksi QRIS tidak ditemukan"))

	doc = frappe.get_doc("URY QRIS Payment", {"order_id": order_id})
	assert_invoice_access(doc.invoice)
	if midtrans_enabled() and doc.channel == "Dynamic":
		doc, _applied = _refresh_from_midtrans(doc)
	return {
		"order_id": doc.order_id,
		"amount": doc.amount,
		"status": doc.status,
		"qr_url": doc.qr_url,
	}


def settled_dynamic_amount(invoice):
	if not frappe.db.table_exists("URY QRIS Payment"):
		return 0.0
	rows = frappe.get_all(
		"URY QRIS Payment",
		filters={"invoice": invoice, "channel": "Dynamic", "status": "Settlement"},
		fields=["amount", "transaction_id"],
	)
	return sum(flt(row.amount) for row in rows if row.transaction_id)


def assert_qris_ready(invoice, payments, qris_static_confirmed=0, qris_reference=None):
	qris_amount = sum(flt(row.get("amount")) for row in payments if is_qris_mode(row.get("mode_of_payment")))
	intent = active_dynamic_intent(invoice)
	settled = settled_dynamic_amount(invoice)

	if midtrans_enabled() and (intent or settled > 0) and qris_amount <= 0:
		frappe.throw(_("Masih ada dana atau intent QRIS. Jangan menutup tagihan dengan metode lain."))

	if qris_amount <= 0:
		return

	if midtrans_enabled():
		if settlement_covers_qris(settled, qris_amount):
			return
		frappe.throw(_("QRIS dinamis belum lunas. Tunggu konfirmasi settlement sebelum menutup tagihan."))

	if not int(qris_static_confirmed or 0):
		frappe.throw(_("Konfirmasi bahwa QRIS statis sudah diterima sebelum menutup tagihan."))
	if qris_reference:
		for row in payments:
			if is_qris_mode(row.get("mode_of_payment")) and not row.get("reference_no"):
				row["reference_no"] = qris_reference


@frappe.whitelist(allow_guest=True)
def midtrans_notification():
	payload = frappe.request.get_json(silent=True) if frappe.request else None
	if not payload:
		payload = frappe.form_dict or {}

	server_key = _midtrans_server_key()
	if not server_key or not verify_midtrans_signature(payload, server_key):
		frappe.throw(_("Notifikasi QRIS tidak sah"), frappe.PermissionError)

	order_id = payload.get("order_id")
	if not order_id or not frappe.db.exists("URY QRIS Payment", {"order_id": order_id}):
		return {"ok": True, "ignored": True}

	doc = frappe.get_doc("URY QRIS Payment", {"order_id": order_id})
	_lock_invoice(doc.invoice)
	# Notification is only a trigger. Status comes from the provider API.
	doc, applied = _refresh_from_midtrans(doc)
	if applied:
		frappe.db.commit()
	return {"ok": True, "status": doc.status, "applied": applied}


@frappe.whitelist()
def reconcile_qris_invoice(invoice):
	"""Refresh provider state and cancel a still-pending charge before invoice cancel."""
	_require_cashier()
	assert_invoice_access(invoice)
	_lock_invoice(invoice)
	if not frappe.db.table_exists("URY QRIS Payment"):
		return get_payment_state(invoice)

	rows = frappe.get_all(
		"URY QRIS Payment",
		filters={"invoice": invoice, "channel": "Dynamic", "status": ["in", ["Pending", "Settlement"]]},
		fields=["name"],
	)
	for row in rows:
		doc = frappe.get_doc("URY QRIS Payment", row.name)
		if midtrans_enabled() and doc.order_id:
			doc, _applied = _refresh_from_midtrans(doc)
		if doc.status == "Pending" and midtrans_enabled():
			try:
				_request_midtrans("POST", f"/v2/{doc.order_id}/cancel")
			except Exception:
				pass
			doc, _applied = _refresh_from_midtrans(doc)
		if doc.status == "Settlement":
			frappe.throw(_("Dana QRIS sudah masuk. Refund di penyedia dulu sebelum membatalkan tagihan."))
	return get_payment_state(invoice)


@frappe.whitelist()
def get_payment_state(invoice, additional_discount=None):
	_require_cashier()
	assert_invoice_access(invoice)
	invoice_doc = frappe.get_doc("POS Invoice", invoice)
	payable = _preview_payable(invoice_doc, additional_discount)
	intent = active_dynamic_intent(invoice)
	settled = settled_dynamic_amount(invoice)
	return {
		"invoice": invoice,
		"modified": str(invoice_doc.modified),
		"payable": payable,
		"dynamic_enabled": midtrans_enabled(),
		"static_fallback": not midtrans_enabled(),
		"settled_amount": settled,
		"intent_status": intent.status if intent else None,
		"intent_amount": flt(intent.amount) if intent else 0,
		"order_id": intent.order_id if intent else None,
	}
