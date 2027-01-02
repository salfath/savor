import frappe
from frappe import _
from frappe.utils import flt, now_datetime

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


def invoice_branch(invoice):
	return invoice.branch or frappe.db.get_value("POS Profile", invoice.pos_profile, "branch")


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


def expected_productions(invoice):
	from ury.ury.api.ury_kot_generate import get_all_production_item_groups

	branch = invoice_branch(invoice)
	if not branch:
		return []
	productions = frappe.db.get_all("URY Production Unit", filters={"branch": branch}, fields=["name"])
	needed = []
	for production in productions:
		groups = frappe.get_all(
			"URY Production Item Groups",
			fields=["item_group"],
			filters={"parent": production.name, "parenttype": "URY Production Unit"},
		)
		group_names = {row.item_group for row in groups}
		for row in invoice.items:
			item_group = frappe.db.get_value("Item", row.item_code, "item_group")
			if item_group in group_names:
				needed.append(production.name)
				break
	return needed


def missing_productions(invoice):
	missing = []
	for production in expected_productions(invoice):
		if not frappe.db.exists(
			"URY KOT",
			{"invoice": invoice.name, "docstatus": 1, "production": production},
		):
			missing.append(production)
	return missing


def _kot_qty_by_production(invoice_name):
	covered = {}
	kots = frappe.get_all(
		"URY KOT",
		filters={"invoice": invoice_name, "docstatus": 1},
		fields=["name", "production", "type"],
	)
	for kot in kots:
		rows = frappe.get_all(
			"URY KOT Items",
			filters={"parent": kot.name},
			fields=["item", "quantity", "cancelled_qty"],
		)
		bucket = covered.setdefault(kot.production, {})
		for row in rows:
			qty = flt(row.cancelled_qty or 0) * -1 if kot.type in {"Cancelled", "Partially cancelled"} else flt(row.quantity)
			if kot.type in {"Cancelled", "Partially cancelled"}:
				qty = -abs(flt(row.cancelled_qty or row.quantity))
			bucket[row.item] = bucket.get(row.item, 0) + qty
	return covered


def invoice_kitchen_complete(invoice):
	from ury.ury.api.ury_kot_generate import get_all_production_item_groups

	expected = expected_productions(invoice)
	if not expected:
		return True
	covered = _kot_qty_by_production(invoice.name)
	branch = invoice_branch(invoice)
	for production in expected:
		groups = {
			row.item_group
			for row in frappe.get_all(
				"URY Production Item Groups",
				fields=["item_group"],
				filters={"parent": production, "parenttype": "URY Production Unit"},
			)
		}
		needed = {}
		for row in invoice.items:
			if frappe.db.get_value("Item", row.item_code, "item_group") in groups:
				needed[row.item_code] = needed.get(row.item_code, 0) + flt(row.qty)
		sent = covered.get(production, {})
		for item_code, qty in needed.items():
			if flt(sent.get(item_code)) + 0.0001 < qty:
				return False
	return True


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


def persist_kitchen_failure(invoice, error):
	_upsert_pending_ticket(invoice.name, error=str(error))
	frappe.log_error(
		f"KOT Creation Failed for {invoice.name}: {error}",
		"KOT Error",
	)


def create_missing_production_kots(invoice):
	"""Create only kitchen tickets for production units that are still missing."""
	from ury.ury.api.ury_kot_generate import kot_execute

	if invoice_kitchen_complete(invoice):
		_upsert_pending_ticket(invoice.name, done=True)
		return True

	current_items = _kot_items(invoice)
	if not current_items:
		_upsert_pending_ticket(invoice.name, done=True)
		return True

	previous_items = []
	existing = frappe.get_all("URY KOT", filters={"invoice": invoice.name, "docstatus": 1}, pluck="name")
	if existing:
		sent = {}
		for kot_name in existing:
			for row in frappe.get_all("URY KOT Items", filters={"parent": kot_name}, fields=["item", "quantity", "cancelled_qty"]):
				sent[row.item] = sent.get(row.item, 0) + flt(row.quantity) - abs(flt(row.cancelled_qty))
		previous_items = [
			{"item": code, "item_code": code, "item_name": code, "qty": qty}
			for code, qty in sent.items()
			if qty > 0
		]
	kot_execute(
		invoice.name,
		invoice.customer,
		invoice.restaurant_table,
		current_items,
		previous_items,
		invoice.get("custom_comments"),
	)
	if not invoice_kitchen_complete(invoice):
		raise frappe.ValidationError(_("Tiket dapur belum lengkap untuk semua unit produksi."))
	_upsert_pending_ticket(invoice.name, done=True)
	return True


def create_paid_invoice_kot(invoice):
	"""Create the first kitchen ticket for a paid Pay Now invoice, once."""
	return create_missing_production_kots(invoice)


def fire_pending_kot_after_payment(invoice):
	"""Create the first kitchen ticket after a Pay Now invoice is paid."""
	if not invoice_requires_payment_before_kitchen(invoice):
		return

	try:
		create_paid_invoice_kot(invoice)
	except Exception as exc:
		persist_kitchen_failure(invoice, exc)


def _claim_pending_ticket(name):
	frappe.db.sql(
		"""
		update `tabURY Pending Kitchen Ticket`
		set status='Claiming', last_attempt=%s
		where name=%s and status='Pending'
		""",
		(now_datetime(), name),
	)
	count = frappe.db.sql("select row_count()")[0][0]
	return int(count or 0) == 1


def retry_pending_kitchen_tickets():
	"""Retry durable kitchen tickets for Pay Now, Pay Later, and self-order."""
	if not frappe.db.exists("DocType", "URY Pending Kitchen Ticket"):
		return

	stale_before = frappe.utils.add_to_date(now_datetime(), minutes=-5)
	frappe.db.sql(
		"""
		update `tabURY Pending Kitchen Ticket`
		set status='Pending'
		where status='Claiming' and ifnull(last_attempt, '2000-01-01') < %s
		""",
		stale_before,
	)
	rows = frappe.get_all(
		"URY Pending Kitchen Ticket",
		filters={"status": "Pending"},
		fields=["name", "invoice", "attempts"],
		limit=50,
	)
	for row in rows:
		if not row.invoice or not frappe.db.exists("POS Invoice", row.invoice):
			continue
		if not _claim_pending_ticket(row.name):
			continue
		invoice = frappe.get_doc("POS Invoice", row.invoice)
		if invoice.docstatus == 2:
			frappe.db.set_value(
				"URY Pending Kitchen Ticket",
				row.name,
				{"status": "Failed", "last_error": "Invoice cancelled"},
				update_modified=False,
			)
			continue
		if invoice_requires_payment_before_kitchen(invoice) and invoice.docstatus != 1:
			frappe.db.set_value("URY Pending Kitchen Ticket", row.name, "status", "Pending")
			continue
		try:
			create_missing_production_kots(invoice)
		except Exception as exc:
			_upsert_pending_ticket(invoice.name, error=str(exc))
			frappe.log_error(
				f"KOT retry failed for {invoice.name}: {exc}",
				"KOT Error",
			)


def bill_mode_label(mode):
	return _("Bayar Langsung") if normalize_bill_mode(mode) == PAY_NOW else _("Bayar Nanti")
