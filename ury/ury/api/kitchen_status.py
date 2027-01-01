import frappe
from frappe import _
from frappe.utils import get_datetime

from ury.ury_pos.api import getBranch

KITCHEN_STATUSES = ("Received", "Cooked", "Served", "Cancelled")
STATUS_LABELS = {
	"Received": "Diterima",
	"Cooked": "Siap",
	"Served": "Disajikan",
	"Cancelled": "Dibatalkan",
}


def _assert_kot_write(kot_doc):
	if frappe.session.user == "Guest":
		frappe.throw(_("Login required"), frappe.PermissionError)
	if not frappe.has_permission("URY KOT", "write", doc=kot_doc):
		frappe.throw(_("Not permitted to update this KOT"), frappe.PermissionError)

	try:
		session_branch = getBranch()
	except Exception:
		if frappe.session.user == "Administrator" or "System Manager" in frappe.get_roles():
			session_branch = None
		else:
			raise

	if session_branch and kot_doc.branch and kot_doc.branch != session_branch:
		frappe.throw(_("You do not have permission to modify KOTs from other branches."), frappe.PermissionError)


def _item_status(row):
	return row.get("kitchen_status") or "Received"


def all_active_items_served(kot_doc):
	active = [row for row in kot_doc.kot_items if _item_status(row) != "Cancelled"]
	return bool(active) and all(_item_status(row) == "Served" for row in active)


def mark_kot_served(kot_doc):
	current_time = get_datetime()
	production_time = current_time - kot_doc.creation
	frappe.db.set_value("URY KOT", kot_doc.name, "start_time_serv", current_time.strftime("%H:%M:%S"))
	frappe.db.set_value("URY KOT", kot_doc.name, "production_time", production_time.total_seconds() / 60)
	frappe.db.set_value("URY KOT", kot_doc.name, "order_status", "Served")
	for row in kot_doc.kot_items:
		if _item_status(row) != "Cancelled":
			frappe.db.set_value("URY KOT Items", row.name, "kitchen_status", "Served")


@frappe.whitelist(methods=["POST"])
def set_kot_item_status(kot, item_row, status):
	if frappe.request and frappe.request.method != "POST":
		frappe.throw(_("POST requests only"), frappe.PermissionError)

	if status not in KITCHEN_STATUSES:
		frappe.throw(_("Invalid kitchen status"))

	kot_doc = frappe.get_doc("URY KOT", kot)
	_assert_kot_write(kot_doc)

	target = None
	for row in kot_doc.kot_items:
		if row.name == item_row:
			target = row
			break
	if not target:
		frappe.throw(_("KOT item not found"))

	frappe.db.set_value("URY KOT Items", target.name, "kitchen_status", status)
	kot_doc.reload()

	if all_active_items_served(kot_doc) and kot_doc.order_status != "Served":
		mark_kot_served(kot_doc)

	if kot_doc.production and kot_doc.branch:
		frappe.publish_realtime(f"kot_update_{kot_doc.branch}_{kot_doc.production}")

	return {
		"kot": kot_doc.name,
		"item_row": item_row,
		"status": status,
		"label": STATUS_LABELS[status],
		"order_status": frappe.db.get_value("URY KOT", kot_doc.name, "order_status"),
	}
