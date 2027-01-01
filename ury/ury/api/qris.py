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
	payment_type = (payload.get("payment_type") or "qris").lower()
	return payment_type in {"qris", "gopay"}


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


def _apply_provider_update(doc, payload):
	"""Apply a Midtrans payload without trusting client-supplied amount or status."""
	if not provider_is_qris(payload):
		frappe.log_error(f"QRIS provider mismatch for {doc.order_id}: {payload}", "Savor QRIS")
		return doc, False

	paid = payload.get("gross_amount")
	if paid not in (None, "") and not amounts_match(paid, doc.amount):
		frappe.log_error(
			f"QRIS amount mismatch for {doc.order_id}: intent {doc.amount}, provider {paid}",
			"Savor QRIS",
		)
		return doc, False

	next_status = _normalize_status(payload)
	if doc.status == "Settlement" and next_status != "Settlement":
		if next_status == "Cancel":
			doc.status = "Cancel"
			doc.transaction_id = payload.get("transaction_id") or doc.transaction_id
			_save_qris_payment(doc)
			frappe.log_error(
				f"QRIS {doc.order_id} dibatalkan atau direfund setelah settlement.",
				"Savor QRIS",
			)
			return doc, True
		return doc, False

	if doc.status == "Settlement" and next_status == "Settlement":
		return doc, True

	doc.status = next_status
	doc.transaction_id = payload.get("transaction_id") or doc.transaction_id
	_save_qris_payment(doc)
	return doc, True


@frappe.whitelist()
def get_qris_capability():
	_require_cashier()
	enabled = midtrans_enabled()
	return {
		"dynamic_enabled": enabled,
		"static_fallback": not enabled,
	}


@frappe.whitelist()
def create_qris_charge(invoice, amount):
	_require_cashier()
	assert_invoice_access(invoice)
	if not midtrans_enabled():
		frappe.throw(_("QRIS dinamis belum diatur. Konfirmasi QRIS statis setelah tamu membayar."))

	invoice_doc = frappe.get_doc("POS Invoice", invoice)
	if invoice_doc.docstatus != 0:
		frappe.throw(_("Tagihan ini sudah ditutup"))

	amount = authorized_qris_amount(invoice_doc, amount)
	pending = _pending_dynamic(invoice_doc.name)
	if pending:
		if amounts_match(pending.amount, amount):
			if pending.status != "Settlement" and pending.order_id:
				pending, _applied = _refresh_from_midtrans(pending)
			return _charge_payload(pending)
		frappe.throw(_("Masih ada QRIS dinamis yang berjalan untuk tagihan ini. Tunggu atau batalkan dulu."))

	order_id = f"SVR-{invoice_doc.name}-{frappe.generate_hash(length=8)}"
	body = _request_midtrans(
		"POST",
		"/v2/charge",
		{
			"payment_type": "qris",
			"transaction_details": {
				"order_id": order_id,
				"gross_amount": int(round(amount)),
			},
			"qris": {"acquirer": "gopay"},
		},
	)
	paid = body.get("gross_amount")
	if paid not in (None, "") and not amounts_match(paid, amount):
		frappe.throw(_("Nominal QRIS dari penyedia tidak sesuai tagihan."))

	doc = frappe.get_doc(
		{
			"doctype": "URY QRIS Payment",
			"invoice": invoice_doc.name,
			"order_id": order_id,
			"amount": amount,
			"status": _normalize_status(body),
			"qr_url": _qr_url(body),
			"qr_string": body.get("qr_string"),
			"transaction_id": body.get("transaction_id"),
			"channel": "Dynamic",
		}
	)
	_save_qris_payment(doc)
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
	if doc.status != "Settlement" and midtrans_enabled() and doc.channel == "Dynamic":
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
	if qris_amount <= 0:
		return

	if midtrans_enabled():
		settled = settled_dynamic_amount(invoice)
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
	doc, applied = _apply_provider_update(doc, payload)
	if applied:
		frappe.db.commit()
	return {"ok": True, "status": doc.status, "applied": applied}
