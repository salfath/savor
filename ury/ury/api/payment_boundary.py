# Copyright (c) 2026, Savor and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import flt

from ury.ury.api.cashier_payment import validate_cashier_payments
from ury.ury.api.payment_methods import is_qris_mode
from ury.ury.api.qris import (
	active_dynamic_intent,
	midtrans_enabled,
	settled_dynamic_amount,
	settlement_covers_qris,
)


def invoice_payment_rows(doc):
	rows = []
	for row in doc.get("payments") or []:
		amount = flt(row.amount if hasattr(row, "amount") else row.get("amount"))
		if amount <= 0:
			continue
		rows.append(
			{
				"mode_of_payment": row.mode_of_payment if hasattr(row, "mode_of_payment") else row.get("mode_of_payment"),
				"amount": amount,
				"reference_no": getattr(row, "reference_no", None) if hasattr(row, "reference_no") else row.get("reference_no"),
			}
		)
	return rows


def cluster_invoice_names(doc):
	names = [doc.name]
	merged = doc.get("custom_merged_pos_invoice")
	if merged and merged not in names:
		names.append(merged)
	return names


def cluster_payable_total(doc):
	payable = flt(doc.rounded_total or doc.grand_total)
	merged = doc.get("custom_merged_pos_invoice")
	if merged and frappe.db.exists("POS Invoice", merged):
		target = frappe.db.get_value(
			"POS Invoice",
			merged,
			["rounded_total", "grand_total", "docstatus"],
			as_dict=True,
		)
		if target and int(target.docstatus or 0) == 0:
			payable += flt(target.rounded_total or target.grand_total)
	return payable


def cluster_payment_rows(doc):
	rows = invoice_payment_rows(doc)
	merged = doc.get("custom_merged_pos_invoice")
	if merged and frappe.db.exists("POS Invoice", merged):
		target = frappe.get_doc("POS Invoice", merged)
		if target.docstatus == 0:
			rows.extend(invoice_payment_rows(target))
	return rows


def assert_invoice_profile_consistency(doc, pos_profile=None):
	profile_name = pos_profile or doc.pos_profile
	if not profile_name:
		frappe.throw(_("Pengaturan kasir wajib diisi"))
	profile = frappe.db.get_value(
		"POS Profile",
		profile_name,
		["name", "branch", "company"],
		as_dict=True,
	)
	if not profile:
		frappe.throw(_("Pengaturan kasir tidak ditemukan"))
	if doc.pos_profile and doc.pos_profile != profile_name:
		frappe.throw(_("Pengaturan kasir tidak sesuai tagihan."))
	if doc.branch and profile.branch and doc.branch != profile.branch:
		frappe.throw(_("Cabang tagihan tidak sesuai pengaturan kasir."))
	if doc.company and profile.company and doc.company != profile.company:
		frappe.throw(_("Perusahaan tagihan tidak sesuai pengaturan kasir."))

	merged = doc.get("custom_merged_pos_invoice")
	if merged and frappe.db.exists("POS Invoice", merged):
		target = frappe.db.get_value(
			"POS Invoice",
			merged,
			["branch", "company", "pos_profile"],
			as_dict=True,
		)
		if target and target.branch and doc.branch and target.branch != doc.branch:
			frappe.throw(_("Tagihan gabungan harus berada di cabang yang sama."))
		if target and target.company and doc.company and target.company != doc.company:
			frappe.throw(_("Tagihan gabungan harus berada di perusahaan yang sama."))
	return profile


def assert_provider_ledger_consistency(invoice, payments):
	"""Reject tender changes that would orphan an active or settled QRIS intent."""
	qris_amount = sum(flt(row.get("amount")) for row in payments if is_qris_mode(row.get("mode_of_payment")))
	intent = active_dynamic_intent(invoice)
	settled = settled_dynamic_amount(invoice)

	if not midtrans_enabled():
		return

	if intent and intent.status == "Pending" and qris_amount <= 0:
		frappe.throw(_("Masih ada QRIS dinamis yang berjalan. Jangan ganti metode sebelum dibatalkan atau kedaluwarsa."))
	if intent and intent.status == "Pending" and qris_amount > 0 and not settlement_covers_qris(settled, qris_amount):
		frappe.throw(_("QRIS dinamis belum lunas. Tunggu konfirmasi settlement sebelum menutup tagihan."))
	if settled > 0:
		if qris_amount <= 0:
			frappe.throw(_("Dana QRIS sudah masuk. Rekonsiliasi dulu sebelum mengganti metode pembayaran."))
		if not settlement_covers_qris(settled, qris_amount):
			frappe.throw(_("QRIS dinamis belum lunas. Tunggu konfirmasi settlement sebelum menutup tagihan."))


def assert_pos_invoice_submit_payments(doc, qris_static_confirmed=0, qris_reference=None):
	"""Enforce payment invariants on every POS Invoice submit path."""
	if getattr(frappe.flags, "ury_bill_split", False) or getattr(frappe.flags, "in_bill_merge_sync", False):
		return

	assert_invoice_profile_consistency(doc)
	merged = doc.get("custom_merged_pos_invoice")
	if merged and frappe.db.exists("POS Invoice", merged) and frappe.db.get_value("POS Invoice", merged, "docstatus") == 0:
		payments = cluster_payment_rows(doc)
		payable = cluster_payable_total(doc)
	else:
		payments = invoice_payment_rows(doc)
		payable = flt(doc.rounded_total or doc.grand_total)
	if not payments:
		frappe.throw(_("Isi jumlah pembayaran terlebih dahulu"))

	validate_cashier_payments(
		doc.name,
		payments,
		payable,
		qris_static_confirmed,
		qris_reference,
	)
	assert_provider_ledger_consistency(doc.name, payments)


def assert_pos_invoice_cancel_safe(doc):
	if settled_dynamic_amount(doc.name) > 0 or active_dynamic_intent(doc.name):
		if not getattr(frappe.flags, "savor_qris_reconcile", False):
			frappe.throw(_("Batalkan atau rekonsiliasi QRIS dulu sebelum membatalkan tagihan."))
