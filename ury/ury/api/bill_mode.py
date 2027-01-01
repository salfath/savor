import frappe
from frappe import _

PAY_LATER = "Pay Later"
PAY_NOW = "Pay Now"

_PAY_NOW_ALIASES = {
	PAY_NOW,
	"Closed Bill",
	"Bayar Langsung",
}


def normalize_bill_mode(value):
	"""Map profile/invoice values to the two URY bill modes."""
	if value in _PAY_NOW_ALIASES:
		return PAY_NOW
	return PAY_LATER


def get_bill_mode(pos_profile):
	"""Read bill mode from a POS Profile name or document."""
	if not pos_profile:
		return PAY_LATER

	if isinstance(pos_profile, str):
		value = frappe.db.get_value("POS Profile", pos_profile, "custom_bill_mode")
	else:
		value = pos_profile.get("custom_bill_mode")

	return normalize_bill_mode(value)


def invoice_requires_payment_before_kitchen(invoice):
	"""Pay Now invoices stay off the kitchen until the invoice is submitted."""
	mode = normalize_bill_mode(getattr(invoice, "custom_bill_mode", None) or get_bill_mode(invoice.pos_profile))
	return mode == PAY_NOW


def fire_pending_kot_after_payment(invoice):
	"""Create the first kitchen ticket after a Pay Now invoice is paid."""
	from ury.ury.api.ury_kot_generate import kot_execute

	if not invoice_requires_payment_before_kitchen(invoice):
		return

	existing = frappe.db.exists("URY KOT", {"invoice": invoice.name, "docstatus": 1})
	if existing:
		return

	current_items = [
		{
			"item": row.item_code,
			"item_code": row.item_code,
			"item_name": row.item_name,
			"qty": row.qty,
			"comments": getattr(row, "comment", None) or "",
		}
		for row in invoice.items
	]
	if not current_items:
		return

	try:
		kot_execute(invoice.name, invoice.customer, invoice.restaurant_table, current_items, [], invoice.get("custom_comments"))
	except Exception as exc:
		frappe.log_error(f"KOT Creation Failed after payment: {exc}", "KOT Error")


def bill_mode_label(mode):
	return _("Bayar Langsung") if normalize_bill_mode(mode) == PAY_NOW else _("Bayar Nanti")
