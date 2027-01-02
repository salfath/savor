# Copyright (c) 2026, Savor and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import flt

from ury.ury.api.cashier_payment import validate_cashier_payments
from ury.ury.api.payment_methods import is_qris_mode
from ury.ury.api.qris import (
	cluster_open_ledger,
	lock_invoice_cluster,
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
	names = [doc.name] if getattr(doc, "name", None) else []
	merged = doc.get("custom_merged_pos_invoice") if hasattr(doc, "get") else None
	if merged and merged not in names:
		names.append(merged)
	if doc.name and frappe.db.exists("DocType", "POS Invoice"):
		partners = frappe.get_all(
			"POS Invoice",
			filters={"custom_merged_pos_invoice": doc.name, "docstatus": ["<", 2]},
			pluck="name",
		)
		for partner in partners:
			if partner not in names:
				names.append(partner)
	return names


def cluster_payable_total(doc):
	payable = 0.0
	for name in cluster_invoice_names(doc):
		if name == doc.name:
			payable += flt(doc.rounded_total or doc.grand_total)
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


def cluster_payment_rows(doc):
	rows = invoice_payment_rows(doc)
	for name in cluster_invoice_names(doc):
		if name == doc.name or not frappe.db.exists("POS Invoice", name):
			continue
		target = frappe.get_doc("POS Invoice", name)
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

	for name in cluster_invoice_names(doc):
		if name == doc.name or not frappe.db.exists("POS Invoice", name):
			continue
		target = frappe.db.get_value(
			"POS Invoice",
			name,
			["branch", "company", "pos_profile"],
			as_dict=True,
		)
		if target and target.branch and doc.branch and target.branch != doc.branch:
			frappe.throw(_("Tagihan gabungan harus berada di cabang yang sama."))
		if target and target.company and doc.company and target.company != doc.company:
			frappe.throw(_("Tagihan gabungan harus berada di perusahaan yang sama."))
	return profile


def assert_cluster_mutable(doc, action):
	"""Block split, merge, or tender edits while a QRIS intent is still open."""
	if getattr(frappe.flags, "savor_qris_reconcile", False):
		return
	ledger = cluster_open_ledger(cluster_invoice_names(doc) or [doc.name])
	if ledger["blocked"]:
		frappe.throw(
			_("Tidak dapat {0} selama QRIS masih aktif atau belum direkonsiliasi.").format(action)
		)


def assert_provider_ledger_consistency(invoices, payments):
	"""Reject tender changes that would orphan QRIS funds on any cluster invoice."""
	qris_amount = sum(flt(row.get("amount")) for row in payments if is_qris_mode(row.get("mode_of_payment")))
	ledger = cluster_open_ledger(invoices)
	open_amount = ledger["open_amount"]
	pending = ledger["pending"]

	if pending and qris_amount <= 0:
		frappe.throw(_("Masih ada QRIS dinamis yang berjalan. Jangan ganti metode sebelum dibatalkan atau kedaluwarsa."))
	if pending and qris_amount > 0 and open_amount <= 0:
		frappe.throw(_("QRIS dinamis belum lunas. Tunggu konfirmasi settlement sebelum menutup tagihan."))
	if open_amount > 0:
		if qris_amount <= 0:
			frappe.throw(_("Dana QRIS sudah masuk. Rekonsiliasi dulu sebelum mengganti metode pembayaran."))
		if open_amount - qris_amount > 0.5:
			frappe.throw(_("QRIS settlement melebihi jumlah tagihan. Rekonsiliasi dulu sebelum menutup."))
		if abs(open_amount - qris_amount) > 0.5:
			frappe.throw(_("QRIS dinamis belum lunas. Tunggu konfirmasi settlement sebelum menutup tagihan."))


def allocate_cluster_payments(primary, partner, payments):
	"""Distribute mixed tender across two invoices without copying one tender onto every row."""
	primary_req = flt(primary.rounded_total or primary.grand_total)
	partner_req = flt(partner.rounded_total or partner.grand_total)
	primary.set("payments", [])
	partner.set("payments", [])
	for row in payments:
		remaining = flt(row.get("amount"))
		mode = row.get("mode_of_payment")
		reference_no = row.get("reference_no")
		if primary_req > 0 and remaining > 0:
			give = min(remaining, primary_req)
			primary.append("payments", {"mode_of_payment": mode, "amount": give, "reference_no": reference_no})
			remaining -= give
			primary_req -= give
		if partner_req > 0 and remaining > 0:
			give = min(remaining, partner_req)
			partner.append("payments", {"mode_of_payment": mode, "amount": give, "reference_no": reference_no})
			remaining -= give
			partner_req -= give
	if primary_req > 0.005 or partner_req > 0.005:
		frappe.throw(_("Alokasi pembayaran gabungan tidak menutup kedua tagihan."))


def assert_pos_invoice_submit_payments(doc, qris_static_confirmed=0, qris_reference=None):
	"""Enforce payment invariants on every POS Invoice submit path."""
	if getattr(frappe.flags, "ury_bill_split", False):
		return
	if getattr(frappe.flags, "in_bill_merge_sync", False) and getattr(frappe.flags, "savor_cluster_validated", False):
		return

	lock_invoice_cluster(cluster_invoice_names(doc) or [doc.name])
	assert_invoice_profile_consistency(doc)
	names = cluster_invoice_names(doc) or [doc.name]
	if len(names) > 1:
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
	assert_provider_ledger_consistency(names, payments)
	frappe.flags.savor_cluster_validated = True


def assert_pos_invoice_cancel_safe(doc):
	lock_invoice_cluster(cluster_invoice_names(doc) or [doc.name])
	ledger = cluster_open_ledger(cluster_invoice_names(doc) or [doc.name])
	if ledger["blocked"] and not getattr(frappe.flags, "savor_qris_reconcile", False):
		frappe.throw(_("Batalkan atau rekonsiliasi QRIS dulu sebelum membatalkan tagihan."))
