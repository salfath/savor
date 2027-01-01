# Copyright (c) 2026, Savor and contributors
# For license information, please see license.txt

CASH_MODES = {"Cash", "Tunai"}
CARD_MODES = {"Card", "Kartu", "Credit Card", "Debit Card"}
QRIS_MODES = {"QRIS"}

PAYMENT_LABELS = {
	"Cash": "Tunai",
	"Tunai": "Tunai",
	"Card": "Kartu",
	"Kartu": "Kartu",
	"Credit Card": "Kartu kredit",
	"Debit Card": "Kartu debit",
	"QRIS": "QRIS",
	"Bank Transfer": "Transfer bank",
	"Wire Transfer": "Transfer bank",
}


def payment_label(mode):
	if not mode:
		return ""
	return PAYMENT_LABELS.get(mode, mode)


def is_cash_mode(mode):
	return (mode or "") in CASH_MODES


def is_qris_mode(mode):
	return (mode or "") in QRIS_MODES


def is_card_mode(mode):
	return (mode or "") in CARD_MODES
