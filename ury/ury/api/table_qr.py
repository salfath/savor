import io

import frappe
from frappe import _
from frappe.utils import get_url

from ury.ury.api.self_ordering import generate_qr_token

QR_ROLES = {
	"Administrator",
	"System Manager",
	"URY Admin",
	"URY Manager",
}


def _require_manager():
	if frappe.session.user == "Guest":
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	if not QR_ROLES.intersection(frappe.get_roles()):
		frappe.throw(_("Not permitted"), frappe.PermissionError)


def _qr_svg(url):
	import pyqrcode

	buffer = io.BytesIO()
	pyqrcode.create(url).svg(buffer, scale=4, quiet_zone=2)
	return buffer.getvalue().decode("utf-8")


def _profile_for_branch(branch):
	return frappe.db.get_value(
		"URY Self Ordering Profile",
		{"branch": branch, "enabled": 1},
		"name",
	)


@frappe.whitelist()
def ensure_qr_ordering(branch):
	"""Create or enable a signed QR profile for the branch. Secret stays server-side."""
	_require_manager()
	if not branch or branch == "all":
		frappe.throw(_("Pilih cabang terlebih dahulu"))

	profile_name = _profile_for_branch(branch)
	if profile_name:
		frappe.db.set_value(
			"URY Self Ordering Profile",
			profile_name,
			{"enable_qr_table_ordering": 1, "enable_request_bill": 1, "enabled": 1},
		)
		return {"profile": profile_name, "created": 0}

	pos_profile = frappe.db.get_value(
		"POS Profile",
		{"branch": branch},
		["name", "customer"],
		as_dict=True,
	)
	if not pos_profile:
		frappe.throw(_("Pengaturan kasir cabang belum diatur"))

	restaurant = frappe.db.get_value("URY Restaurant", {"branch": branch}, "name")
	if not restaurant:
		frappe.throw(_("Restoran cabang belum diatur"))

	profile = frappe.get_doc(
		{
			"doctype": "URY Self Ordering Profile",
			"name": f"{branch} QR",
			"profile_name": f"{branch} QR",
			"restaurant": restaurant,
			"branch": branch,
			"pos_profile": pos_profile.name,
			"default_customer": pos_profile.customer,
			"enabled": 1,
			"enable_qr_table_ordering": 1,
			"enable_request_bill": 1,
			"allow_add_to_running_table": 1,
			"show_item_images": 1,
		}
	)
	profile.insert()
	return {"profile": profile.name, "created": 1}


@frappe.whitelist()
def list_table_qr_links(branch):
	_require_manager()
	if not branch or branch == "all":
		frappe.throw(_("Pilih cabang terlebih dahulu"))

	profile = _profile_for_branch(branch)
	if not profile:
		frappe.throw(_("Pengaturan pesan dari meja untuk cabang ini belum aktif"))

	tables = frappe.get_all(
		"URY Table",
		filters={"branch": branch},
		fields=["name"],
		order_by="name asc",
	)
	links = []
	for table in tables:
		token = generate_qr_token(profile, table.name)
		path = f"/order?t={token}"
		url = get_url(path)
		links.append(
			{
				"table": table.name,
				"path": path,
				"url": url,
				"svg": _qr_svg(url),
			}
		)

	pickup_enabled = frappe.db.get_value("URY Self Ordering Profile", profile, "enable_qr_pickup_ordering")
	pickup = None
	if pickup_enabled:
		token = generate_qr_token(profile)
		path = f"/order?t={token}"
		url = get_url(path)
		pickup = {"path": path, "url": url, "svg": _qr_svg(url)}

	return {"profile": profile, "tables": links, "pickup": pickup}
