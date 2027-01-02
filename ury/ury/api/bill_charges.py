# Copyright (c) 2026, Savor and contributors
# For license information, please see license.txt

from decimal import Decimal, ROUND_HALF_UP

import frappe
from frappe import _
from frappe.utils import flt

SERVICE_DESCRIPTION = "Service"
PBJT_DESCRIPTION = "PBJT"


def round_idr(value):
	return float(Decimal(str(flt(value))).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def compute_bill_charges(net_total, discount_amount, service_percent, pbjt_percent):
	"""Hitung service dan PBJT sekali per tagihan.

	Urutan resto Indonesia: subtotal → diskon → service dari dasar setelah
	diskon → PBJT dari dasar setelah diskon ditambah service.
	"""
	base = max(0.0, flt(net_total) - flt(discount_amount))
	service = round_idr(base * flt(service_percent) / 100.0) if flt(service_percent) else 0.0
	pbjt_base = base + service
	pbjt = round_idr(pbjt_base * flt(pbjt_percent) / 100.0) if flt(pbjt_percent) else 0.0
	return {
		"base": round_idr(base),
		"service_percent": flt(service_percent),
		"service_amount": service,
		"pbjt_percent": flt(pbjt_percent),
		"pbjt_amount": pbjt,
		"pbjt_base": round_idr(pbjt_base),
		"grand_total": round_idr(base + service + pbjt),
	}


def restaurant_charge_settings(restaurant_name):
	if not restaurant_name:
		return None
	fields = [
		"name",
		"company",
		"service_charge_percent",
		"pbjt_percent",
		"service_charge_account",
		"pbjt_account",
		"default_tax_template",
	]
	if not frappe.db.has_column("URY Restaurant", "service_charge_percent"):
		return None
	return frappe.db.get_value("URY Restaurant", restaurant_name, fields, as_dict=True)


def savor_charges_enabled(settings):
	if not settings:
		return False
	return flt(settings.get("service_charge_percent")) > 0 or flt(settings.get("pbjt_percent")) > 0


def _charge_account(settings, fieldname):
	account = settings.get(fieldname)
	if not account:
		frappe.throw(_("Akun pajak resto belum diatur. Isi akun service atau PBJT di pengaturan cabang."))
	row = frappe.db.get_value("Account", account, ["company", "is_group", "root_type", "account_type"], as_dict=True)
	if not row:
		frappe.throw(_("Akun pajak resto tidak ditemukan."))
	if int(row.is_group or 0):
		frappe.throw(_("Akun pajak resto tidak boleh berupa akun grup."))
	if fieldname == "pbjt_account":
		if row.root_type != "Liability":
			frappe.throw(_("Akun PBJT harus berupa akun kewajiban."))
		if row.account_type and row.account_type not in {"Tax", "Chargeable"}:
			frappe.throw(_("Akun PBJT harus bertipe pajak."))
	elif fieldname == "service_charge_account":
		if row.root_type not in {"Liability", "Income"}:
			frappe.throw(_("Akun service charge harus kewajiban atau pendapatan."))
	elif row.root_type and row.root_type not in {"Liability", "Income", "Expense"}:
		frappe.throw(_("Akun pajak resto harus liability, income, atau expense."))
	company = settings.get("company")
	if company and row.company and row.company != company:
		frappe.throw(_("Akun pajak resto harus milik perusahaan cabang yang sama."))
	return account


def _invoice_restaurant(doc):
	if getattr(doc, "restaurant", None):
		return doc.restaurant
	if getattr(doc, "pos_profile", None):
		return frappe.db.get_value("POS Profile", doc.pos_profile, "restaurant")
	if getattr(doc, "branch", None):
		return frappe.db.get_value("URY Restaurant", {"branch": doc.branch}, "name")
	return None


def _skip_charges(doc):
	if getattr(doc, "order_type", None) == "Aggregators" and getattr(doc, "branch", None):
		return frappe.db.get_value("Branch", doc.branch, "custom_no_taxes") == 1
	return False


def apply_restaurant_charges(doc):
	"""Pasang baris service lalu PBJT pada invoice. Template pajak lama
	dipakai hanya jika kedua tarif Savor masih nol."""
	if _skip_charges(doc):
		return

	settings = restaurant_charge_settings(_invoice_restaurant(doc))
	if not savor_charges_enabled(settings):
		return

	doc.taxes_and_charges = None
	doc.set("taxes", [])

	service_percent = flt(settings.service_charge_percent)
	pbjt_percent = flt(settings.pbjt_percent)

	if service_percent:
		doc.append(
			"taxes",
			{
				"charge_type": "On Net Total",
				"account_head": _charge_account(settings, "service_charge_account"),
				"description": SERVICE_DESCRIPTION,
				"rate": service_percent,
			},
		)

	if pbjt_percent:
		row = {
			"charge_type": "On Previous Row Total" if service_percent else "On Net Total",
			"account_head": _charge_account(settings, "pbjt_account"),
			"description": PBJT_DESCRIPTION,
			"rate": pbjt_percent,
		}
		if service_percent:
			row["row_id"] = 1
		doc.append("taxes", row)


def _tax_row_kind(row):
	description = (getattr(row, "description", None) or "").strip()
	account = getattr(row, "account_head", None) or ""
	blob = f"{description} {account}".lower()
	if description in {SERVICE_DESCRIPTION, "Service Charge"} or description.lower() == "service":
		return "service"
	if description == PBJT_DESCRIPTION or "pbjt" in blob:
		return "pbjt"
	return "other"


def _other_tax_label(rows):
	blob = " ".join(
		f"{(getattr(row, 'description', None) or '')} {(getattr(row, 'account_head', None) or '')}"
		for row in rows
	).lower()
	if "ppn" in blob or "vat" in blob:
		return "PPN"
	return "Pajak"


def charge_breakdown(doc):
	service_amount = 0.0
	pbjt_amount = 0.0
	other_tax = 0.0
	other_rows = []
	for row in doc.get("taxes") or []:
		amount = flt(row.tax_amount)
		kind = _tax_row_kind(row)
		if kind == "service":
			service_amount += amount
		elif kind == "pbjt":
			pbjt_amount += amount
		else:
			other_tax += amount
			other_rows.append(row)
	tax_amount = pbjt_amount or other_tax
	if pbjt_amount:
		tax_label = "PBJT"
	elif other_tax:
		tax_label = _other_tax_label(other_rows)
	else:
		tax_label = ""
	return {
		"service_amount": service_amount,
		"pbjt_amount": pbjt_amount,
		"other_tax_amount": other_tax,
		"tax_amount": tax_amount,
		"tax_label": tax_label,
	}


@frappe.whitelist()
def get_bill_preview(invoice, additional_discount=None):
	from ury.ury.api.access import assert_invoice_access

	assert_invoice_access(invoice)

	doc = frappe.get_doc("POS Invoice", invoice)
	from ury.ury.api.payment_boundary import cluster_payable_total
	from ury.ury.api.qris import cluster_revision
	from ury.ury.doctype.ury_order.ury_order import _validate_additional_discount

	doc.additional_discount_percentage = _validate_additional_discount(additional_discount, doc.pos_profile)
	apply_restaurant_charges(doc)
	doc.calculate_taxes_and_totals()
	breakdown = charge_breakdown(doc)
	discount_amount = flt(doc.discount_amount)
	payable = cluster_payable_total(doc)
	return {
		"net_total": flt(doc.net_total),
		"discount_amount": discount_amount,
		"service_amount": breakdown["service_amount"],
		"pbjt_amount": breakdown["pbjt_amount"],
		"other_tax_amount": breakdown["other_tax_amount"],
		"tax_amount": breakdown["tax_amount"],
		"tax_label": breakdown["tax_label"],
		"grand_total": flt(doc.grand_total),
		"rounded_total": flt(doc.rounded_total or doc.grand_total),
		"payable": payable,
		"modified": cluster_revision(doc),
	}
