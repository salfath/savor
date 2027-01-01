import frappe
from frappe import _
from frappe.utils import now_datetime

PAY_LATER = "Pay Later"
PAY_NOW = "Pay Now"

_PAY_NOW_ALIASES = {
	PAY_NOW,
	"Closed Bill",
	"Bayar Langsung",
}

MAX_KOT_ATTEMPTS = 8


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


def _invoice_has_kot(invoice_name):
	return bool(frappe.db.exists("URY KOT", {"invoice": invoice_name, "docstatus": 1}))


def _pending_ticket(invoice_name):
	if not frappe.db.exists("DocType", "URY Pending Kitchen Ticket"):
		return None
	name = frappe.db.get_value("URY Pending Kitchen Ticket", {"invoice": invoice_name}, "name")
	if not name:
		return None
	return frappe.get_doc("URY Pending Kitchen Ticket", name)


def _upsert_pending_ticket(invoice_name, error=None, done=False):
	if not frappe.db.exists("DocType", "URY Pending Kitchen Ticket"):
		return None
	doc = _pending_ticket(invoice_name)
	if not doc:
		doc = frappe.get_doc(
			{
				"doctype": "URY Pending Kitchen Ticket",
				"invoice": invoice_name,
				"status": "Pending",
				"attempts": 0,
			}
		)
	doc.attempts = int(doc.attempts or 0) + (0 if done and not error else 1)
	doc.last_attempt = now_datetime()
	if done:
		doc.status = "Done"
		doc.last_error = None
	else:
		doc.status = "Failed" if doc.attempts >= MAX_KOT_ATTEMPTS else "Pending"
		doc.last_error = (error or "")[:500]
	if doc.is_new():
		doc.insert(ignore_permissions=True)
	else:
		doc.save(ignore_permissions=True)
	return doc


def _kot_items(invoice):
	return [
		{
			"item": row.item_code,
			"item_code": row.item_code,
			"item_name": row.item_name,
			"qty": row.qty,
			"comments": getattr(row, "comment", None) or "",
		}
		for row in invoice.items
	]


def create_paid_invoice_kot(invoice):
	"""Create the first kitchen ticket for a paid Pay Now invoice, once."""
	from ury.ury.api.ury_kot_generate import kot_execute

	if _invoice_has_kot(invoice.name):
		_upsert_pending_ticket(invoice.name, done=True)
		return True

	current_items = _kot_items(invoice)
	if not current_items:
		_upsert_pending_ticket(invoice.name, done=True)
		return True

	kot_execute(
		invoice.name,
		invoice.customer,
		invoice.restaurant_table,
		current_items,
		[],
		invoice.get("custom_comments"),
	)
	if not _invoice_has_kot(invoice.name):
		raise frappe.ValidationError(_("Tiket dapur tidak terbentuk setelah pembayaran."))
	_upsert_pending_ticket(invoice.name, done=True)
	return True


def fire_pending_kot_after_payment(invoice):
	"""Create the first kitchen ticket after a Pay Now invoice is paid."""
	if not invoice_requires_payment_before_kitchen(invoice):
		return

	try:
		create_paid_invoice_kot(invoice)
	except Exception as exc:
		_upsert_pending_ticket(invoice.name, error=str(exc))
		frappe.log_error(
			f"KOT Creation Failed after payment for {invoice.name}: {exc}",
			"KOT Error",
		)


def retry_pending_kitchen_tickets():
	"""Retry durable Pay Now kitchen tickets that failed after payment."""
	if not frappe.db.exists("DocType", "URY Pending Kitchen Ticket"):
		return

	rows = frappe.get_all(
		"URY Pending Kitchen Ticket",
		filters={"status": "Pending"},
		fields=["name", "invoice", "attempts"],
		limit=50,
	)
	for row in rows:
		if not row.invoice or not frappe.db.exists("POS Invoice", row.invoice):
			continue
		invoice = frappe.get_doc("POS Invoice", row.invoice)
		if invoice.docstatus != 1:
			continue
		try:
			create_paid_invoice_kot(invoice)
		except Exception as exc:
			_upsert_pending_ticket(invoice.name, error=str(exc))
			frappe.log_error(
				f"KOT retry failed for {invoice.name}: {exc}",
				"KOT Error",
			)


def bill_mode_label(mode):
	return _("Bayar Langsung") if normalize_bill_mode(mode) == PAY_NOW else _("Bayar Nanti")
