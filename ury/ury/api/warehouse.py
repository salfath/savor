import frappe
from frappe import _
from frappe.utils import flt

WAREHOUSE_ROLES = {
	"Administrator",
	"System Manager",
	"URY Admin",
	"URY Manager",
}

LOW_STOCK_MAX = 10


def _require_manager():
	if frappe.session.user == "Guest":
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	if not WAREHOUSE_ROLES.intersection(frappe.get_roles()):
		frappe.throw(_("Not permitted"), frappe.PermissionError)


def classify_stock(qty):
	"""Old Savor treated qty 1-10 as sedikit. Habis is empty stock."""
	quantity = flt(qty)
	if quantity <= 0:
		return "habis"
	if quantity <= LOW_STOCK_MAX:
		return "sedikit"
	return "cukup"


def _warehouse_for_branch(branch):
	if not branch or branch == "all":
		frappe.throw(_("Pilih cabang terlebih dahulu"))
	warehouse = frappe.db.get_value("POS Profile", {"branch": branch}, "warehouse")
	if not warehouse:
		frappe.throw(_("Lokasi stok cabang belum diatur pada pengaturan kasir"))
	return warehouse


def _stock_items():
	raw_material = []
	if frappe.db.exists("Item Group", "Raw Material"):
		raw_material = frappe.get_all(
			"Item",
			filters={"disabled": 0, "is_stock_item": 1, "item_group": "Raw Material"},
			fields=["name", "item_name", "stock_uom", "item_group"],
			order_by="item_name asc",
		)
	if raw_material:
		return raw_material
	return frappe.get_all(
		"Item",
		filters={"disabled": 0, "is_stock_item": 1},
		fields=["name", "item_name", "stock_uom", "item_group"],
		order_by="item_name asc",
	)


@frappe.whitelist()
def get_warehouse_stock(branch, stock_filter="all"):
	_require_manager()
	warehouse = _warehouse_for_branch(branch)
	rows = []
	for item in _stock_items():
		qty = flt(frappe.db.get_value("Bin", {"item_code": item.name, "warehouse": warehouse}, "actual_qty"))
		status = classify_stock(qty)
		if stock_filter in ("habis", "sedikit", "cukup") and status != stock_filter:
			continue
		rows.append(
			{
				"item_code": item.name,
				"item_name": item.item_name,
				"stock_uom": item.stock_uom,
				"item_group": item.item_group,
				"qty": qty,
				"status": status,
				"warehouse": warehouse,
			}
		)
	return {"warehouse": warehouse, "items": rows}


@frappe.whitelist()
def get_purchase_options(branch):
	_require_manager()
	warehouse = _warehouse_for_branch(branch)
	return {
		"warehouse": warehouse,
		"suppliers": frappe.get_all("Supplier", fields=["name", "supplier_name"], order_by="supplier_name asc"),
		"items": [
			{"name": item.name, "item_name": item.item_name, "stock_uom": item.stock_uom}
			for item in _stock_items()
		],
	}


@frappe.whitelist()
def create_stock_item(item_name, stock_uom="Nos"):
	_require_manager()
	name = (item_name or "").strip()
	if not name:
		frappe.throw(_("Nama bahan wajib diisi"))
	if frappe.db.exists("Item", name):
		frappe.throw(_("Item sudah ada"))

	if not frappe.db.exists("Item Group", "Raw Material"):
		group = frappe.get_doc(
			{
				"doctype": "Item Group",
				"item_group_name": "Raw Material",
				"parent_item_group": "All Item Groups",
			}
		)
		group.insert()

	uom = stock_uom if stock_uom and frappe.db.exists("UOM", stock_uom) else "Nos"
	item = frappe.get_doc(
		{
			"doctype": "Item",
			"item_code": name,
			"item_name": name,
			"item_group": "Raw Material",
			"stock_uom": uom,
			"is_stock_item": 1,
			"is_purchase_item": 1,
			"is_sales_item": 0,
			"include_item_in_manufacturing": 1,
		}
	)
	item.insert()
	return {"item_code": item.name, "item_name": item.item_name, "stock_uom": item.stock_uom}


@frappe.whitelist()
def create_supplier(supplier_name):
	_require_manager()
	name = (supplier_name or "").strip()
	if not name:
		frappe.throw(_("Nama supplier wajib diisi"))
	if frappe.db.exists("Supplier", name):
		return {"name": name, "supplier_name": name}

	group = "Local" if frappe.db.exists("Supplier Group", "Local") else "All Supplier Groups"
	supplier = frappe.get_doc(
		{
			"doctype": "Supplier",
			"supplier_name": name,
			"supplier_group": group,
			"supplier_type": "Company",
		}
	)
	supplier.insert()
	return {"name": supplier.name, "supplier_name": supplier.supplier_name}


@frappe.whitelist()
def create_direct_purchase(branch, supplier, items):
	"""Receive stock immediately through Purchase Order and Purchase Receipt."""
	_require_manager()
	warehouse = _warehouse_for_branch(branch)
	if not supplier or not frappe.db.exists("Supplier", supplier):
		frappe.throw(_("Pemasok wajib diisi"))

	if isinstance(items, str):
		items = frappe.parse_json(items)
	if not items:
		frappe.throw(_("Daftar bahan tidak boleh kosong"))

	company = frappe.db.get_value("POS Profile", {"branch": branch}, "company")
	if not company:
		frappe.throw(_("Perusahaan cabang belum diatur"))

	po = frappe.new_doc("Purchase Order")
	po.supplier = supplier
	po.company = company
	po.schedule_date = frappe.utils.nowdate()
	po.set_warehouse = warehouse

	for row in items:
		item_code = row.get("item_code")
		qty = flt(row.get("qty"))
		rate = flt(row.get("rate"))
		if not item_code or not frappe.db.exists("Item", item_code):
			frappe.throw(_("Item tidak ditemukan"))
		if not frappe.db.get_value("Item", item_code, "is_stock_item"):
			frappe.throw(_("Hanya item stok yang bisa dibeli ke gudang"))
		if qty <= 0:
			frappe.throw(_("Jumlah harus lebih dari 0"))
		if rate < 0:
			frappe.throw(_("Harga tidak boleh negatif"))
		po.append(
			"items",
			{
				"item_code": item_code,
				"qty": qty,
				"rate": rate,
				"schedule_date": po.schedule_date,
				"warehouse": warehouse,
			},
		)

	po.insert()
	po.submit()

	from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_receipt

	receipt = make_purchase_receipt(po.name)
	receipt.insert()
	receipt.submit()

	return {
		"purchase_order": po.name,
		"purchase_receipt": receipt.name,
		"warehouse": warehouse,
	}
