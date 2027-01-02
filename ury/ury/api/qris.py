# Copyright (c) 2026, Savor and contributors
# For license information, please see license.txt
#
# QRIS kasir. Server Key Midtrans hanya dibaca dari site_config, tidak dari
# klien dan tidak dari repo. Tamu tidak memanggil modul ini.

import hashlib
import json
import time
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


def qris_stub_enabled():
	return bool(frappe.conf.get("savor_qris_stub"))


def midtrans_enabled():
	return bool(_midtrans_server_key()) or qris_stub_enabled()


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


OPEN_INTENT_STATUSES = {"Initiated", "Unknown", "Pending", "Settlement", "PartialRefund", "Chargeback"}
PENDING_STATUSES = {"Initiated", "Unknown", "Pending"}
FUNDED_STATUSES = {"Settlement", "PartialRefund", "Chargeback"}
TERMINAL_STATUSES = {"Expire", "Cancel", "Deny", "Reconciled"}
ALLOWED_TRANSITIONS = {
	"Initiated": {"Initiated", "Unknown", "Pending", "Settlement", "Expire", "Cancel", "Deny"},
	"Unknown": {"Unknown", "Pending", "Settlement", "PartialRefund", "Chargeback", "Expire", "Cancel", "Deny"},
	"Pending": {"Pending", "Settlement", "PartialRefund", "Chargeback", "Expire", "Cancel", "Deny"},
	"Settlement": {"Settlement", "PartialRefund", "Chargeback", "Cancel"},
	"PartialRefund": {"PartialRefund", "Chargeback", "Cancel", "Reconciled"},
	"Chargeback": {"Chargeback", "Reconciled"},
	"Expire": {"Expire", "Reconciled"},
	"Cancel": {"Cancel", "Reconciled"},
	"Deny": {"Deny", "Reconciled"},
	"Reconciled": {"Reconciled"},
}


class MidtransNotFound(Exception):
	pass


class MidtransTransient(Exception):
	pass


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
	if status == "partial_refund":
		return "PartialRefund"
	if status == "chargeback":
		return "Chargeback"
	if status in {"cancel", "refund"}:
		return "Cancel"
	if status == "deny":
		return "Deny"
	return "Pending"


def _log_qris_error(message):
	try:
		frappe.log_error(title="Savor QRIS", message=message)
	except Exception:
		frappe.logger("savor.qris").error(message)


def _stub_cache_key(order_id):
	return f"savor_qris_stub:{order_id}"


def _parse_stub_payload(raw):
	if isinstance(raw, list):
		raw = raw[-1] if raw else None
	if isinstance(raw, dict) and raw:
		return dict(raw)
	if isinstance(raw, str) and raw:
		try:
			parsed = json.loads(raw)
			if isinstance(parsed, dict) and parsed:
				return parsed
		except ValueError:
			pass
	return {}


def _stub_payload(order_id):
	key = _stub_cache_key(order_id)
	rows = frappe.db.sql(
		"""
		select defvalue
		from `tabDefaultValue`
		where parent=%s and defkey=%s
		order by modified desc, creation desc
		""",
		("__global", key),
	)
	parsed = _parse_stub_payload(rows[0][0] if rows else None)
	if parsed:
		return parsed
	return _parse_stub_payload(frappe.cache().get_value(key))


def set_qris_stub_payload(order_id, payload):
	if not qris_stub_enabled():
		frappe.throw(_("Stub QRIS tidak aktif."))
	current = _stub_payload(order_id)
	current.update(payload or {})
	if "force_transient" not in (payload or {}):
		current.pop("force_transient", None)
	if "force_not_found" not in (payload or {}):
		current.pop("force_not_found", None)
	if not (payload or {}).get("order_id"):
		current["order_id"] = order_id
	key = _stub_cache_key(order_id)
	frappe.db.sql("delete from `tabDefaultValue` where parent=%s and defkey=%s", ("__global", key))
	frappe.defaults.clear_defaults_cache("__global")
	frappe.db.set_global(key, json.dumps(current))
	frappe.cache().set_value(key, current)
	return current


def _stub_midtrans(method, path, payload=None):
	if method == "POST" and path == "/v2/charge":
		order_id = ((payload or {}).get("transaction_details") or {}).get("order_id")
		amount = ((payload or {}).get("transaction_details") or {}).get("gross_amount")
		raw_posts = frappe.db.get_global("savor_qris_stub_posts")
		if isinstance(raw_posts, list):
			raw_posts = raw_posts[0] if raw_posts else 0
		posts = int(raw_posts or frappe.cache().get_value("savor_qris_stub_posts") or 0) + 1
		frappe.db.set_global("savor_qris_stub_posts", posts)
		frappe.cache().set_value("savor_qris_stub_posts", posts)
		body = {
			"order_id": order_id,
			"gross_amount": str(amount),
			"transaction_id": f"stub-{order_id}",
			"payment_type": "qris",
			"fraud_status": "accept",
			"transaction_status": "pending",
			"status_code": "201",
			"actions": [{"name": "generate-qr-code", "url": "https://example.test/qr"}],
		}
		set_qris_stub_payload(order_id, body)
		return body
	order_id = path.split("/")[2] if path.count("/") >= 2 else ""
	stored = _stub_payload(order_id)
	if method == "POST" and path.endswith("/cancel"):
		if not stored:
			raise MidtransNotFound("not found")
		stored["transaction_status"] = "cancel"
		stored["status_code"] = "200"
		set_qris_stub_payload(order_id, stored)
		return stored
	if method == "GET":
		if stored.get("force_not_found") or not stored:
			raise MidtransNotFound("not found")
		if stored.get("force_transient"):
			raise MidtransTransient("stub timeout")
		return stored
	raise MidtransTransient("stub unsupported")


def _request_midtrans(method, path, payload=None):
	if qris_stub_enabled():
		return _stub_midtrans(method, path, payload)
	url = f"{_midtrans_base_url()}{path}"
	try:
		response = requests.request(
			method,
			url,
			headers=_auth_header(),
			data=json.dumps(payload) if payload is not None else None,
			timeout=20,
		)
	except requests.RequestException as exc:
		raise MidtransTransient(str(exc)) from exc
	try:
		body = response.json()
	except ValueError:
		body = {"status_message": response.text}
	provider_code = str(body.get("status_code") or response.status_code)
	if response.status_code == 404 or provider_code == "404":
		raise MidtransNotFound(body.get("status_message") or "not found")
	if response.status_code >= 500 or provider_code.startswith("5"):
		raise MidtransTransient(body.get("status_message") or "provider error")
	if response.status_code >= 400:
		_log_qris_error(f"Midtrans {method} {path} failed: {body}")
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


def cluster_invoice_names(invoice_doc):
	name = invoice_doc if isinstance(invoice_doc, str) else getattr(invoice_doc, "name", None)
	names = [name] if name else []
	if not name or not frappe.db.exists("POS Invoice", name):
		return names
	merged = frappe.db.get_value("POS Invoice", name, "custom_merged_pos_invoice")
	if merged and merged not in names:
		names.append(merged)
	for partner in frappe.get_all(
		"POS Invoice",
		filters={"custom_merged_pos_invoice": name, "docstatus": ["<", 2]},
		pluck="name",
	):
		if partner not in names:
			names.append(partner)
	return names


def _invoice_payable_total(invoice_doc):
	payable = 0.0
	for name in cluster_invoice_names(invoice_doc) or [invoice_doc.name]:
		if name == invoice_doc.name:
			payable += flt(invoice_doc.rounded_total or invoice_doc.grand_total)
			continue
		if not frappe.db.exists("POS Invoice", name):
			continue
		target = frappe.db.get_value(
			"POS Invoice",
			name,
			["rounded_total", "grand_total", "docstatus"],
			as_dict=True,
		)
		if target and int(target.docstatus or 0) == 0:
			payable += flt(target.rounded_total or target.grand_total)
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
	if not invoice:
		return
	lock_name = f"savor-qris-{invoice}"
	held = set(getattr(frappe.local, "savor_qris_locks", set()) or set())
	if lock_name not in held:
		# Advisory lock first so a mid-request commit cannot invert lock order.
		acquired = frappe.db.sql("select get_lock(%s, 10)", lock_name)
		if not acquired or not acquired[0] or not acquired[0][0]:
			frappe.throw(_("Transaksi QRIS sedang diproses. Coba lagi."))
		held.add(lock_name)
		frappe.local.savor_qris_locks = held
		_bind_qris_lock_hooks(lock_name)
	frappe.db.sql("select name from `tabPOS Invoice` where name=%s for update", invoice)


def _bind_qris_lock_hooks(lock_name):
	frappe.db.after_commit.add(lambda name=lock_name: _release_qris_lock_after_commit(name))
	frappe.db.after_rollback.add(lambda name=lock_name: _release_qris_lock(name))


def _release_qris_lock_after_commit(lock_name):
	# Never re-enqueue onto the after_commit queue that is currently draining.
	if getattr(frappe.flags, "savor_qris_keep_lock", False):
		return
	_release_qris_lock(lock_name)


def _rebind_held_qris_locks():
	held = set(getattr(frappe.local, "savor_qris_locks", set()) or set())
	for lock_name in held:
		_bind_qris_lock_hooks(lock_name)


def persist_qris_intent_boundary(invoices):
	"""Commit a durable intent, keep advisory locks, then restore row locks and hooks."""
	frappe.flags.savor_qris_keep_lock = True
	try:
		frappe.db.commit()
	finally:
		frappe.flags.savor_qris_keep_lock = False
	lock_invoice_cluster(invoices)
	_rebind_held_qris_locks()


def _release_qris_lock(lock_name):
	frappe.db.sql("select release_lock(%s)", lock_name)
	held = set(getattr(frappe.local, "savor_qris_locks", set()) or set())
	held.discard(lock_name)
	frappe.local.savor_qris_locks = held


def lock_invoice_cluster(invoices):
	for invoice in sorted({name for name in invoices or [] if name}):
		_lock_invoice(invoice)


def _pending_dynamic(invoice):
	return _cluster_intent(invoice, PENDING_STATUSES)


def active_dynamic_intent(invoice):
	return _cluster_intent_row(invoice, OPEN_INTENT_STATUSES)


def _settled_dynamic(invoice):
	return _cluster_intent(invoice, FUNDED_STATUSES)


def _intent_fields():
	fields = ["name", "invoice", "status", "amount", "order_id", "transaction_id"]
	if frappe.db.has_column("URY QRIS Payment", "refunded_amount"):
		fields.extend(["refunded_amount", "net_amount"])
	if frappe.db.has_column("URY QRIS Payment", "lookup_health"):
		fields.append("lookup_health")
	return fields


def _cluster_intent_row(invoice, statuses):
	if not frappe.db.table_exists("URY QRIS Payment"):
		return None
	names = cluster_invoice_names(invoice) or [invoice if isinstance(invoice, str) else invoice.name]
	rows = frappe.get_all(
		"URY QRIS Payment",
		filters={"invoice": ["in", names], "channel": "Dynamic", "status": ["in", list(statuses)]},
		fields=_intent_fields(),
		order_by="creation desc",
		limit=1,
	)
	return rows[0] if rows else None


def _cluster_intent(invoice, statuses):
	row = _cluster_intent_row(invoice, statuses)
	if not row:
		return None
	return frappe.get_doc("URY QRIS Payment", row.name)


def cluster_canonical_invoice(invoice):
	names = cluster_invoice_names(invoice) or [invoice if isinstance(invoice, str) else invoice.name]
	return sorted(name for name in names if name)[0]


def cluster_open_intents(invoice):
	if not frappe.db.table_exists("URY QRIS Payment"):
		return []
	names = cluster_invoice_names(invoice) or [invoice if isinstance(invoice, str) else invoice.name]
	return frappe.get_all(
		"URY QRIS Payment",
		filters={"invoice": ["in", names], "channel": "Dynamic", "status": ["in", list(OPEN_INTENT_STATUSES)]},
		fields=_intent_fields(),
		order_by="creation desc",
	)


def assert_single_cluster_intent(invoice):
	rows = cluster_open_intents(invoice)
	if len(rows) > 1:
		frappe.throw(_("Cluster tagihan memiliki lebih dari satu intent QRIS. Rekonsiliasi dulu."))
	pending = [row for row in rows if row.status in PENDING_STATUSES]
	funded = [row for row in rows if row.status in FUNDED_STATUSES]
	if pending and funded:
		frappe.throw(_("Masih ada QRIS pending dan dana masuk pada cluster yang sama. Rekonsiliasi dulu."))
	return rows[0] if rows else None


def cluster_revision(invoice):
	parts = []
	for name in sorted(cluster_invoice_names(invoice) or [invoice if isinstance(invoice, str) else invoice.name]):
		modified = frappe.db.get_value("POS Invoice", name, "modified")
		parts.append(f"{name}:{modified}")
	return "|".join(parts)


def _set_lookup_health(doc, health):
	if not frappe.db.has_column("URY QRIS Payment", "lookup_health"):
		return
	current = getattr(doc, "lookup_health", None)
	if not isinstance(current, str):
		current = None
	if current == health or (health == "ok" and not current):
		doc.lookup_health = health
		return
	doc.lookup_health = health
	_save_qris_payment(doc)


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
		_log_qris_error(f"QRIS incomplete provider payload for {doc.order_id}: {payload}")
		return doc, False
	if payload.get("order_id") != doc.order_id:
		_log_qris_error(f"QRIS order mismatch for {doc.order_id}: {payload}")
		return doc, False
	if not provider_is_qris(payload):
		_log_qris_error(f"QRIS provider mismatch for {doc.order_id}: {payload}")
		return doc, False
	if not amounts_match(payload.get("gross_amount"), doc.amount):
		_log_qris_error(
			f"QRIS amount mismatch for {doc.order_id}: intent {doc.amount}, provider {payload.get('gross_amount')}"
		)
		return doc, False

	next_status = _normalize_status(payload)
	if doc.status in {None, "", "Pending"} and next_status == "Pending" and not doc.qr_url:
		next_status = "Pending"
	if not can_transition(doc.status or "Initiated", next_status):
		_log_qris_error(f"QRIS stale transition {doc.status} -> {next_status} for {doc.order_id}")
		return doc, False

	refunded = flt(payload.get("refund_amount") or 0)
	same_identity = doc.status == next_status and (doc.transaction_id or "") == (payload.get("transaction_id") or "")
	if same_identity:
		if next_status in {"PartialRefund", "Chargeback"} and refunded > flt(getattr(doc, "refunded_amount", 0)):
			doc.refunded_amount = refunded
			doc.net_amount = max(flt(doc.amount) - refunded, 0)
			if frappe.db.has_column("URY QRIS Payment", "lookup_health"):
				doc.lookup_health = "ok"
			_save_qris_payment(doc)
			return doc, True
		_set_lookup_health(doc, "ok")
		return doc, True

	_assert_unique_transaction(doc, payload.get("transaction_id"))
	doc.status = next_status
	doc.transaction_id = payload.get("transaction_id")
	if next_status == "PartialRefund":
		doc.refunded_amount = max(refunded, flt(getattr(doc, "refunded_amount", 0)))
		doc.net_amount = max(flt(doc.amount) - flt(doc.refunded_amount), 0)
	elif next_status == "Cancel":
		doc.refunded_amount = flt(doc.amount)
		doc.net_amount = 0
	elif next_status == "Chargeback":
		doc.refunded_amount = max(refunded, flt(getattr(doc, "refunded_amount", 0))) or flt(doc.amount)
		doc.net_amount = max(flt(doc.amount) - flt(doc.refunded_amount), 0)
	elif next_status == "Settlement":
		doc.refunded_amount = 0
		doc.net_amount = flt(doc.amount)
	if frappe.db.has_column("URY QRIS Payment", "lookup_health"):
		doc.lookup_health = "ok"
	_save_qris_payment(doc)
	if next_status == "Cancel" and doc.status == "Cancel":
		_log_qris_error(f"QRIS {doc.order_id} dibatalkan atau direfund. Rekonsiliasi sebelum mengubah tagihan.")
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
	from ury.ury.doctype.ury_order.ury_order import _validate_additional_discount

	discount = _validate_additional_discount(additional_discount, invoice_doc.pos_profile)
	invoice_doc.additional_discount_percentage = discount
	apply_restaurant_charges(invoice_doc)
	invoice_doc.calculate_taxes_and_totals()
	return _invoice_payable_total(invoice_doc)


def _assert_invoice_revision(invoice_doc, expected_modified=None):
	if not expected_modified:
		frappe.throw(_("Revisi tagihan wajib dikirim sebelum memproses pembayaran."))
	current = cluster_revision(invoice_doc)
	if str(expected_modified) == current:
		return
	names = cluster_invoice_names(invoice_doc) or [invoice_doc.name]
	if len(names) == 1 and str(invoice_doc.modified) == str(expected_modified):
		return
	frappe.throw(_("Tagihan berubah. Muat ulang pembayaran sebelum melanjutkan."))


def _stable_order_id(invoice, amount):
	attempt = frappe.db.count(
		"URY QRIS Payment",
		{"invoice": invoice, "channel": "Dynamic"},
	)
	digest = hashlib.sha1(f"{invoice}:{int(round(flt(amount)))}:{attempt}".encode("utf-8")).hexdigest()[:16]
	return f"SVR-{digest}"


@frappe.whitelist()
def create_qris_charge(invoice, amount, additional_discount=None, expected_modified=None):
	_require_cashier()
	assert_invoice_access(invoice)
	if not midtrans_enabled():
		frappe.throw(_("QRIS dinamis belum diatur. Konfirmasi QRIS statis setelah tamu membayar."))

	names = cluster_invoice_names(invoice) or [invoice]
	lock_invoice_cluster(names)
	invoice_doc = frappe.get_doc("POS Invoice", invoice)
	invoice_doc.reload()
	_assert_invoice_revision(invoice_doc, expected_modified)
	if invoice_doc.docstatus != 0:
		frappe.throw(_("Tagihan ini sudah ditutup"))

	payable = _preview_payable(invoice_doc, additional_discount)
	amount = flt(amount)
	if amount <= 0:
		frappe.throw(_("Jumlah QRIS harus lebih dari nol"))
	if amount - payable > AMOUNT_TOLERANCE:
		frappe.throw(_("Jumlah QRIS tidak boleh melebihi total tagihan yang diotorisasi."))

	assert_single_cluster_intent(invoice_doc.name)
	pending = _pending_dynamic(invoice_doc.name)
	if pending:
		return _reuse_dynamic_intent(pending, amount)

	settled = _settled_dynamic(invoice_doc.name)
	if settled:
		net = flt(getattr(settled, "net_amount", None) or settled.amount)
		if settled.status == "Chargeback":
			net = flt(getattr(settled, "net_amount", 0))
		if amounts_match(net, amount):
			return _charge_payload(settled)
		frappe.throw(_("QRIS cluster ini sudah lunas. Rekonsiliasi dulu sebelum membuat charge baru."))

	canonical = cluster_canonical_invoice(invoice_doc)
	assert_invoice_access(canonical)
	order_id = _stable_order_id(canonical, amount)
	existing = _locked_qris_intent(order_id)
	if existing:
		return _reuse_dynamic_intent(existing, amount)

	doc = frappe.get_doc(
		{
			"doctype": "URY QRIS Payment",
			"invoice": canonical,
			"order_id": order_id,
			"amount": amount,
			"net_amount": amount,
			"status": "Initiated",
			"channel": "Dynamic",
		}
	)
	frappe.db.savepoint("savor_qris_intent")
	try:
		_save_qris_payment(doc)
	except (frappe.UniqueValidationError, frappe.DuplicateEntryError):
		frappe.db.rollback(save_point="savor_qris_intent")
		existing = _wait_for_locked_qris_intent(order_id)
		return _reuse_dynamic_intent(existing, amount)
	persist_qris_intent_boundary(cluster_invoice_names(invoice) or [invoice])
	if not _claim_charge(doc):
		return _wait_for_claimed_charge(doc)
	persist_qris_intent_boundary(cluster_invoice_names(invoice) or [invoice])
	return _charge_provider(doc)


def _locked_qris_intent(order_id):
	if not order_id:
		return None
	rows = frappe.db.sql(
		"select name from `tabURY QRIS Payment` where order_id=%s for update",
		order_id,
	)
	if not rows:
		return None
	try:
		return frappe.get_doc("URY QRIS Payment", rows[0][0], for_update=True)
	except frappe.DoesNotExistError:
		return None


def _wait_for_locked_qris_intent(order_id):
	for _ in range(20):
		existing = _locked_qris_intent(order_id)
		if existing:
			return existing
		time.sleep(0.1)
	frappe.throw(_("Status QRIS belum pasti. Coba lagi sebelum menutup tagihan."))


def _reuse_dynamic_intent(pending, amount):
	if not amounts_match(pending.amount, amount):
		frappe.throw(_("Nominal QRIS tidak sesuai intent cluster yang masih berjalan."))
	if pending.order_id:
		pending, _applied, lookup = _refresh_from_midtrans(pending)
		if lookup == "transient":
			frappe.throw(_("Status QRIS belum pasti. Coba lagi sebelum menutup tagihan."))
		if lookup == "not_found":
			return _charge_provider(pending)
	if pending.status in FUNDED_STATUSES:
		net = flt(getattr(pending, "net_amount", None) or pending.amount)
		if pending.status == "Chargeback":
			net = flt(getattr(pending, "net_amount", 0))
		if amounts_match(net, amount):
			return _charge_payload(pending)
		frappe.throw(_("QRIS cluster ini sudah lunas. Rekonsiliasi dulu sebelum membuat charge baru."))
	if pending.status in PENDING_STATUSES and amounts_match(pending.amount, amount):
		if pending.qr_url or pending.qr_string:
			return _charge_payload(pending)
		return _charge_provider(pending)
	if pending.status in PENDING_STATUSES:
		frappe.throw(_("Masih ada QRIS dinamis yang berjalan untuk tagihan ini. Tunggu atau batalkan dulu."))
	return _charge_payload(pending)


def _claim_charge(doc):
	if not frappe.db.has_column("URY QRIS Payment", "claim_owner"):
		return True
	owner = doc.claim_owner or frappe.generate_hash(length=12)
	current = frappe.db.get_value("URY QRIS Payment", doc.name, "claim_owner")
	if current and current == owner:
		return True
	frappe.db.sql(
		"""
		update `tabURY QRIS Payment`
		set claim_owner=%s
		where name=%s and ifnull(claim_owner, '')=''
		""",
		(owner, doc.name),
	)
	claimed = frappe.db.get_value("URY QRIS Payment", doc.name, "claim_owner")
	if claimed != owner:
		return False
	doc.claim_owner = owner
	return True


def _post_charge(doc):
	return _request_midtrans(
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


def _wait_for_claimed_charge(doc):
	for _ in range(12):
		doc, _applied, lookup = _refresh_from_midtrans(doc)
		if lookup == "ok" and (doc.qr_url or doc.qr_string or doc.status in FUNDED_STATUSES):
			return _charge_payload(doc)
		if lookup == "ok" and doc.status in PENDING_STATUSES and (doc.qr_url or doc.qr_string):
			return _charge_payload(doc)
		if lookup == "transient":
			frappe.throw(_("Status QRIS belum pasti. Coba lagi sebelum menutup tagihan."))
		time.sleep(0.25)
		doc.reload()
	frappe.throw(_("Status QRIS belum pasti. Coba lagi sebelum menutup tagihan."))


def _charge_provider(doc):
	if not _claim_charge(doc):
		return _wait_for_claimed_charge(doc)

	persist_qris_intent_boundary(cluster_invoice_names(doc.invoice) or [doc.invoice])
	body = None
	try:
		body = _post_charge(doc)
	except (MidtransTransient, MidtransNotFound, frappe.ValidationError):
		# Intent already persisted. Recover with the same order ID.
		try:
			doc, _applied, lookup = _refresh_from_midtrans(doc)
			if lookup == "not_found":
				body = _post_charge(doc)
			elif lookup == "transient":
				_set_lookup_health(doc, "transient")
				frappe.throw(_("Status QRIS belum pasti. Coba lagi sebelum menutup tagihan."))
			else:
				return _charge_payload(doc)
		except MidtransNotFound:
			body = _post_charge(doc)
		except MidtransTransient:
			_set_lookup_health(doc, "transient")
			frappe.throw(_("Status QRIS belum pasti. Coba lagi sebelum menutup tagihan."))

	if not body:
		frappe.throw(_("QRIS dinamis gagal diproses. Coba lagi sebelum menutup tagihan."))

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
			doc, _applied, _lookup = _refresh_from_midtrans(doc)
		except Exception:
			pass
	return _charge_payload(doc)


def _refresh_from_midtrans(doc):
	try:
		body = _request_midtrans("GET", f"/v2/{doc.order_id}/status")
	except MidtransNotFound:
		_set_lookup_health(doc, "not_found")
		return doc, False, "not_found"
	except MidtransTransient:
		_set_lookup_health(doc, "transient")
		return doc, False, "transient"
	updated, applied = _apply_provider_update(doc, body)
	if not applied:
		_set_lookup_health(updated, "invalid")
		return updated, False, "invalid"
	return updated, applied, "ok"


@frappe.whitelist(methods=["POST"])
def get_qris_status(order_id):
	_require_cashier()
	if not order_id:
		frappe.throw(_("Order QRIS wajib diisi"))
	if not frappe.db.exists("URY QRIS Payment", {"order_id": order_id}):
		frappe.throw(_("Transaksi QRIS tidak ditemukan"))

	invoice = frappe.db.get_value("URY QRIS Payment", {"order_id": order_id}, "invoice")
	assert_invoice_access(invoice)
	lock_invoice_cluster(cluster_invoice_names(invoice) or [invoice])
	doc = frappe.get_doc("URY QRIS Payment", {"order_id": order_id})
	if midtrans_enabled() and doc.channel == "Dynamic":
		doc, _applied, _lookup = _refresh_from_midtrans(doc)
	return {
		"order_id": doc.order_id,
		"amount": doc.amount,
		"status": doc.status,
		"qr_url": doc.qr_url,
	}


def settled_dynamic_amount(invoice):
	if not frappe.db.table_exists("URY QRIS Payment"):
		return 0.0
	fields = ["amount", "transaction_id", "status"]
	if frappe.db.has_column("URY QRIS Payment", "net_amount"):
		fields.extend(["net_amount", "refunded_amount"])
	rows = frappe.get_all(
		"URY QRIS Payment",
		filters={"invoice": invoice, "channel": "Dynamic", "status": ["in", list(FUNDED_STATUSES)]},
		fields=fields,
	)
	total = 0.0
	for row in rows:
		if not row.transaction_id:
			continue
		if row.status == "PartialRefund":
			net = getattr(row, "net_amount", None)
			total += flt(net if net not in (None, "") else flt(row.amount) - flt(getattr(row, "refunded_amount", 0)))
		elif row.status == "Chargeback":
			total += flt(getattr(row, "net_amount", 0))
		else:
			total += flt(row.amount)
	return total


def cluster_open_ledger(invoices):
	pending = False
	open_amount = 0.0
	blocked = False
	names = []
	for invoice in invoices or []:
		for name in cluster_invoice_names(invoice) or [invoice]:
			if name and name not in names:
				names.append(name)
	seen = set()
	for name in names:
		for row in cluster_open_intents(name):
			if row.name in seen:
				continue
			seen.add(row.name)
			blocked = True
			if row.status in PENDING_STATUSES:
				pending = True
		open_amount += settled_dynamic_amount(name)
	if open_amount > 0:
		blocked = True
	return {"pending": pending, "open_amount": open_amount, "blocked": blocked}


def assert_qris_ready(invoice, payments, qris_static_confirmed=0, qris_reference=None):
	qris_amount = sum(flt(row.get("amount")) for row in payments if is_qris_mode(row.get("mode_of_payment")))
	invoices = cluster_invoice_names(invoice) or [invoice]
	ledger = cluster_open_ledger(invoices)
	intent = ledger["blocked"]
	settled = ledger["open_amount"]

	if ledger["pending"]:
		frappe.throw(_("Masih ada QRIS dinamis yang berjalan. Tunggu settlement atau batalkan sebelum menutup tagihan."))

	if (intent or settled > 0) and qris_amount <= 0:
		frappe.throw(_("Masih ada dana atau intent QRIS. Jangan menutup tagihan dengan metode lain."))

	if qris_amount <= 0:
		return

	if intent or settled > 0 or midtrans_enabled():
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

	invoice = frappe.db.get_value("URY QRIS Payment", {"order_id": order_id}, "invoice")
	lock_invoice_cluster(cluster_invoice_names(invoice) or [invoice])
	doc = frappe.get_doc("URY QRIS Payment", {"order_id": order_id})
	# Notification is only a trigger. Status comes from the provider API.
	doc, applied, _lookup = _refresh_from_midtrans(doc)
	if applied:
		frappe.db.commit()
	return {"ok": True, "status": doc.status, "applied": applied}


@frappe.whitelist()
def reconcile_qris_invoice(invoice):
	"""Refresh provider state and cancel a still-pending charge before invoice cancel."""
	_require_cashier()
	assert_invoice_access(invoice)
	names = cluster_invoice_names(invoice) or [invoice]
	lock_invoice_cluster(names)
	if not frappe.db.table_exists("URY QRIS Payment"):
		return refresh_payment_state(invoice)

	rows = frappe.get_all(
		"URY QRIS Payment",
		filters={"invoice": ["in", names], "channel": "Dynamic", "status": ["in", list(OPEN_INTENT_STATUSES)]},
		fields=["name"],
	)
	for row in rows:
		doc = frappe.get_doc("URY QRIS Payment", row.name)
		if midtrans_enabled() and doc.order_id:
			doc, _applied, lookup = _refresh_from_midtrans(doc)
			if lookup == "not_found" and doc.status in PENDING_STATUSES:
				doc.status = "Cancel"
				doc.net_amount = 0
				_save_qris_payment(doc)
		if doc.status in PENDING_STATUSES and midtrans_enabled():
			try:
				_request_midtrans("POST", f"/v2/{doc.order_id}/cancel")
			except MidtransNotFound:
				doc.status = "Cancel"
				doc.net_amount = 0
				_save_qris_payment(doc)
			except MidtransTransient:
				frappe.throw(_("Pembatalan QRIS belum pasti. Coba rekonsiliasi lagi."))
			doc, _applied, lookup = _refresh_from_midtrans(doc)
			if lookup == "transient":
				frappe.throw(_("Status QRIS belum pasti. Coba rekonsiliasi lagi."))
			if lookup == "not_found" and doc.status in PENDING_STATUSES:
				doc.status = "Cancel"
				doc.net_amount = 0
				_save_qris_payment(doc)
		if doc.status in FUNDED_STATUSES and settled_dynamic_amount(doc.invoice) > 0:
			frappe.throw(_("Dana QRIS sudah masuk. Refund di penyedia dulu sebelum membatalkan tagihan."))
		if doc.status == "Chargeback" and flt(getattr(doc, "net_amount", 0)) <= 0:
			doc.status = "Reconciled"
			_save_qris_payment(doc)
		elif doc.status in TERMINAL_STATUSES and doc.status != "Reconciled":
			doc.status = "Reconciled"
			_save_qris_payment(doc)
	return get_payment_state(invoice)


def refresh_cluster_from_provider(invoice, fail_closed=True):
	lookup_ok = True
	if not midtrans_enabled() or not frappe.db.table_exists("URY QRIS Payment"):
		return True
	names = cluster_invoice_names(invoice) or [invoice]
	rows = frappe.get_all(
		"URY QRIS Payment",
		filters={"invoice": ["in", names], "channel": "Dynamic", "status": ["in", list(OPEN_INTENT_STATUSES)]},
		fields=["name"],
	)
	for row in rows:
		doc = frappe.get_doc("URY QRIS Payment", row.name)
		if doc.order_id:
			_doc, applied, lookup = _refresh_from_midtrans(doc)
			if lookup != "ok" or not applied:
				lookup_ok = False
	if fail_closed and not lookup_ok:
		frappe.throw(_("Status QRIS belum pasti. Coba lagi sebelum menutup tagihan."))
	return lookup_ok


def _payment_state_payload(invoice, additional_discount=None, lookup_ok=True):
	invoice_doc = frappe.get_doc("POS Invoice", invoice)
	invoice_doc.reload()
	names = cluster_invoice_names(invoice_doc) or [invoice]
	payable = _preview_payable(invoice_doc, additional_discount)
	intent = active_dynamic_intent(invoice)
	settled = 0.0
	for name in names:
		settled += settled_dynamic_amount(name)
	intent_amount = 0.0
	if intent:
		if intent.status == "PartialRefund":
			intent_amount = flt(getattr(intent, "net_amount", None) or intent.amount)
		elif intent.status == "Chargeback":
			intent_amount = flt(getattr(intent, "net_amount", 0))
		else:
			intent_amount = flt(intent.amount)
	return {
		"invoice": invoice,
		"modified": cluster_revision(invoice_doc),
		"payable": payable,
		"dynamic_enabled": midtrans_enabled(),
		"static_fallback": not midtrans_enabled(),
		"settled_amount": settled,
		"intent_status": intent.status if intent else None,
		"intent_amount": intent_amount,
		"order_id": intent.order_id if intent else None,
		"open_ledger": cluster_open_ledger(names),
		"lookup_ok": lookup_ok,
		"qr_url": intent and frappe.db.get_value("URY QRIS Payment", {"order_id": intent.order_id}, "qr_url"),
	}


@frappe.whitelist(methods=["GET"])
def get_payment_state(invoice, additional_discount=None):
	"""Read-only durable ledger snapshot. Does not call the provider."""
	_require_cashier()
	assert_invoice_access(invoice)
	return _payment_state_payload(invoice, additional_discount, lookup_ok=True)


@frappe.whitelist(methods=["POST"])
def refresh_payment_state(invoice, additional_discount=None):
	"""Refresh provider state and persist the ledger. Safe to poll over POST."""
	_require_cashier()
	assert_invoice_access(invoice)
	names = cluster_invoice_names(invoice) or [invoice]
	lock_invoice_cluster(names)
	lookup_ok = refresh_cluster_from_provider(invoice, fail_closed=False)
	return _payment_state_payload(invoice, additional_discount, lookup_ok=lookup_ok)
