# Copyright (c) 2026, Savor and contributors
# For license information, please see license.txt

import json

import frappe
from frappe import _
from frappe.utils import flt

from ury.ury.api.payment_methods import is_cash_mode
from ury.ury.api.qris import assert_qris_ready


def parse_payments(payments):
	if isinstance(payments, str):
		payments = json.loads(payments)
	rows = []
	for row in payments or []:
		amount = flt(row.get("amount"))
		if amount <= 0:
			continue
		rows.append(
			{
				"mode_of_payment": row.get("mode_of_payment"),
				"amount": amount,
				"reference_no": row.get("reference_no"),
			}
		)
	return rows


def validate_cashier_payments(invoice, payments, payable_total, qris_static_confirmed=0, qris_reference=None):
	rows = parse_payments(payments)
	if not rows:
		frappe.throw(_("Isi jumlah pembayaran terlebih dahulu"))

	payable_total = flt(payable_total)
	cash_amount = sum(row["amount"] for row in rows if is_cash_mode(row["mode_of_payment"]))
	non_cash_amount = sum(row["amount"] for row in rows if not is_cash_mode(row["mode_of_payment"]))
	paid_total = cash_amount + non_cash_amount

	if non_cash_amount - payable_total > 0.005:
		frappe.throw(_("QRIS atau kartu tidak boleh melebihi total tagihan. Kembalian hanya untuk tunai."))
	if paid_total + 0.005 < payable_total:
		frappe.throw(_("Jumlah pembayaran kurang dari total tagihan"))
	if paid_total - payable_total > 0.005 and cash_amount <= 0:
		frappe.throw(_("Kembalian hanya berlaku untuk pembayaran tunai"))

	assert_qris_ready(invoice, rows, qris_static_confirmed, qris_reference)
	return rows
