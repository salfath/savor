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

from ury.ury.api.payment_methods import is_qris_mode

CASHIER_ROLES = {
	"Administrator",
	"System Manager",
	"URY Admin",
	"URY Manager",
	"URY Cashier",
}

SETTLED_STATUSES = {"settlement", "capture"}


def _require_cashier():
	if frappe.session.user == "Guest":
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	if not CASHIER_ROLES.intersection(frappe.get_roles()):
		frappe.throw(_("Hanya kasir yang dapat memproses QRIS"), frappe.PermissionError)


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


def payment_is_settled(payload):
	status = (payload.get("transaction_status") or "").lower()
	fraud = (payload.get("fraud_status") or "accept").lower()
	status_code = str(payload.get("status_code") or "")
	return status_code == "200" and fraud == "accept" and status in SETTLED_STATUSES


def _normalize_status(payload):
	status = (payload.get("transaction_status") or "").lower()
	if payment_is_settled(payload):
		return "Settlement"
	if status == "pending":
		return "Pending"
	if status == "expire":
		return "Expire"
	if status == "cancel":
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
		frappe.throw(_("QRIS dinamis gagal diproses. Gunakan QRIS statis atau coba lagi."))
	return body


def _qr_url(body):
	for action in body.get("actions") or []:
		if action.get("name") == "generate-qr-code" and action.get("url"):
			return action.get("url")
	transaction_id = body.get("transaction_id")
	if transaction_id:
		return f"{_midtrans_base_url()}/v2/qris/{transaction_id}/qr-code"
	return None


def _upsert_qris_payment(values):
	existing = frappe.db.get_value("URY QRIS Payment", {"order_id": values["order_id"]}, "name")
	if existing:
		doc = frappe.get_doc("URY QRIS Payment", existing)
		doc.update(values)
		doc.save(ignore_permissions=True)
		return doc
	doc = frappe.get_doc({"doctype": "URY QRIS Payment", **values})
	doc.insert(ignore_permissions=True)
	return doc


@frappe.whitelist()
def get_qris_capability():
	_require_cashier()
	return {
		"dynamic_enabled": midtrans_enabled(),
		"static_fallback": True,
	}


@frappe.whitelist()
def create_qris_charge(invoice, amount):
	_require_cashier()
	if not midtrans_enabled():
		frappe.throw(_("QRIS dinamis belum diatur. Konfirmasi QRIS statis setelah tamu membayar."))

	amount = flt(amount)
	if amount <= 0:
		frappe.throw(_("Jumlah QRIS harus lebih dari nol"))

	invoice_doc = frappe.get_doc("POS Invoice", invoice)
	if invoice_doc.docstatus != 0:
		frappe.throw(_("Tagihan ini sudah ditutup"))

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
	doc = _upsert_qris_payment(
		{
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
	return {
		"name": doc.name,
		"order_id": doc.order_id,
		"amount": doc.amount,
		"status": doc.status,
		"qr_url": doc.qr_url,
		"qr_string": doc.qr_string,
	}


def _refresh_from_midtrans(order_id):
	body = _request_midtrans("GET", f"/v2/{order_id}/status")
	doc = _upsert_qris_payment(
		{
			"order_id": order_id,
			"invoice": frappe.db.get_value("URY QRIS Payment", {"order_id": order_id}, "invoice"),
			"amount": flt(body.get("gross_amount")),
			"status": _normalize_status(body),
			"transaction_id": body.get("transaction_id"),
			"channel": "Dynamic",
			"qr_url": frappe.db.get_value("URY QRIS Payment", {"order_id": order_id}, "qr_url"),
			"qr_string": frappe.db.get_value("URY QRIS Payment", {"order_id": order_id}, "qr_string"),
		}
	)
	return doc, body


@frappe.whitelist()
def get_qris_status(order_id):
	_require_cashier()
	if not order_id:
		frappe.throw(_("Order QRIS wajib diisi"))
	if not frappe.db.exists("URY QRIS Payment", {"order_id": order_id}):
		frappe.throw(_("Transaksi QRIS tidak ditemukan"))

	doc = frappe.get_doc("URY QRIS Payment", {"order_id": order_id})
	if doc.status != "Settlement" and midtrans_enabled() and doc.channel == "Dynamic":
		doc, _body = _refresh_from_midtrans(order_id)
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
		fields=["amount"],
	)
	return sum(flt(row.amount) for row in rows)


def assert_qris_ready(invoice, payments, qris_static_confirmed=0, qris_reference=None):
	qris_amount = sum(flt(row.get("amount")) for row in payments if is_qris_mode(row.get("mode_of_payment")))
	if qris_amount <= 0:
		return

	if midtrans_enabled():
		settled = settled_dynamic_amount(invoice)
		if settled + 0.005 >= qris_amount:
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
	if doc.status == "Settlement":
		return {"ok": True, "idempotent": True}

	# Jangan mundur dari settlement. Notifikasi pending yang datang belakangan diabaikan.
	next_status = _normalize_status(payload)
	if doc.status == "Settlement" and next_status != "Settlement":
		return {"ok": True, "ignored": True}

	doc.status = next_status
	doc.transaction_id = payload.get("transaction_id") or doc.transaction_id
	doc.save(ignore_permissions=True)
	frappe.db.commit()
	return {"ok": True, "status": doc.status}
