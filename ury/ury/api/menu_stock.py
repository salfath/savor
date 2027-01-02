import frappe
from frappe import _
from frappe.utils import flt


def _warehouse_for_profile(pos_profile):
	if not pos_profile:
		return None
	if isinstance(pos_profile, str):
		return frappe.db.get_value("POS Profile", pos_profile, "warehouse")
	return pos_profile.get("warehouse")


def _bin_qty(item_code, warehouse):
	if not item_code or not warehouse:
		return 0
	if not isinstance(warehouse, str):
		return flt(frappe.db.get_value("Bin", {"item_code": item_code, "warehouse": warehouse}, "actual_qty"))
	rows = frappe.db.sql(
		"""
		select actual_qty from `tabBin`
		where item_code=%s and warehouse=%s
		for update
		""",
		(item_code, warehouse),
	)
	return flt(rows[0][0]) if rows else 0


def _default_bom(item_code):
	return frappe.db.get_value("BOM", {"item": item_code, "is_active": 1, "is_default": 1, "docstatus": 1}, "name")


def _bom_component_qty(ingredient, bom_qty):
	stock_qty = ingredient.get("stock_qty")
	if stock_qty not in (None, ""):
		needed = flt(stock_qty)
	else:
		needed = flt(ingredient.get("qty")) * flt(ingredient.get("conversion_factor") or 1)
	return needed / (flt(bom_qty) or 1)


def stock_components(item_code):
	"""Return stock-UOM demand for one menu item, or None when untracked."""
	if not item_code:
		return None

	is_stock_item = frappe.db.get_value("Item", item_code, "is_stock_item")
	if is_stock_item:
		return {item_code: 1.0}

	bom = _default_bom(item_code)
	if not bom:
		return None

	bom_qty = flt(frappe.db.get_value("BOM", bom, "quantity")) or 1
	ingredients = frappe.get_all(
		"BOM Item",
		filters={"parent": bom},
		fields=["item_code", "qty", "stock_qty", "conversion_factor"],
	)
	if not ingredients:
		return None

	components = {}
	for ingredient in ingredients:
		code = ingredient.get("item_code")
		needed = _bom_component_qty(ingredient, bom_qty)
		if not code or needed <= 0:
			continue
		components[code] = components.get(code, 0) + needed
	return components or None


def get_available_qty(item_code, warehouse, reserved=None):
	"""Return available qty, or None when the item is not stock-tracked."""
	components = stock_components(item_code)
	if components is None:
		return None

	reserved = reserved or {}
	available_batches = None
	for code, needed in components.items():
		if needed <= 0:
			continue
		free = max(_bin_qty(code, warehouse) - flt(reserved.get(code)), 0)
		possible = free / needed
		available_batches = possible if available_batches is None else min(available_batches, possible)

	if available_batches is None:
		return None
	return max(available_batches, 0)


def describe_item_stock(item_code, warehouse, reserved=None):
	available = get_available_qty(item_code, warehouse, reserved=reserved)
	tracked = available is not None
	return {
		"stock_tracked": 1 if tracked else 0,
		"stock_qty": available if tracked else None,
		"out_of_stock": 1 if tracked and available <= 0 else 0,
	}


def _line_stock_qty(item):
	stock_qty = item.get("stock_qty") if hasattr(item, "get") else getattr(item, "stock_qty", None)
	if stock_qty not in (None, ""):
		return flt(stock_qty)
	qty = item.get("qty") if hasattr(item, "get") else getattr(item, "qty", 0)
	factor = item.get("conversion_factor") if hasattr(item, "get") else getattr(item, "conversion_factor", 1)
	return flt(qty) * flt(factor or 1)


def _requested_qty_by_item(items):
	qty_by_item = {}
	name_by_item = {}
	for item in items or []:
		code = item.get("item") or item.get("item_code")
		if not code:
			continue
		qty_by_item[code] = qty_by_item.get(code, 0) + _line_stock_qty(item)
		name_by_item[code] = item.get("item_name") or code
	return qty_by_item, name_by_item


def component_demand(qty_by_item):
	demand = {}
	for item_code, qty in (qty_by_item or {}).items():
		components = stock_components(item_code)
		if not components:
			continue
		for code, needed in components.items():
			demand[code] = demand.get(code, 0) + needed * flt(qty)
	return demand


def lock_warehouse_stock(warehouse):
	if not warehouse:
		return None
	lock_name = f"savor-stock-{warehouse}"
	held = set(getattr(frappe.local, "savor_stock_locks", set()) or set())
	if lock_name in held:
		return lock_name
	acquired = frappe.db.sql("select get_lock(%s, 10)", lock_name)
	if not acquired or not acquired[0] or not acquired[0][0]:
		frappe.throw(_("Stok sedang diperiksa transaksi lain. Coba lagi."))
	return lock_name


def unlock_warehouse_stock(lock_name):
	if lock_name:
		frappe.db.sql("select release_lock(%s)", lock_name)
		held = set(getattr(frappe.local, "savor_stock_locks", set()) or set())
		held.discard(lock_name)
		frappe.local.savor_stock_locks = held


def reserved_component_demand(warehouse, exclude_invoice=None):
	"""Hold ingredients already claimed by other open draft invoices."""
	if not warehouse:
		return {}

	profiles = frappe.get_all("POS Profile", filters={"warehouse": warehouse}, pluck="name")
	if not profiles:
		return {}

	placeholders = ", ".join(["%s"] * len(profiles))
	invoices = [
		row[0]
		for row in frappe.db.sql(
			f"""
			select name from `tabPOS Invoice`
			where docstatus=0 and pos_profile in ({placeholders})
			for update
			""",
			tuple(profiles),
		)
	]
	reserved = {}
	for name in invoices:
		if exclude_invoice and name == exclude_invoice:
			continue
		rows = frappe.db.sql(
			"""
			select item_code, qty, stock_qty, conversion_factor
			from `tabPOS Invoice Item`
			where parent=%s
			for update
			""",
			name,
			as_dict=True,
		)
		qty_by_item, _names = _requested_qty_by_item(rows)
		for code, qty in component_demand(qty_by_item).items():
			reserved[code] = reserved.get(code, 0) + qty
	return reserved


def combined_order_items(existing_items, added_items):
	qty_by_item, names = _requested_qty_by_item(existing_items)
	added_qty, added_names = _requested_qty_by_item(added_items)
	for code, qty in added_qty.items():
		qty_by_item[code] = qty_by_item.get(code, 0) + qty
		names[code] = added_names.get(code) or names.get(code) or code
	return [
		{"item": code, "item_code": code, "item_name": names.get(code) or code, "qty": qty}
		for code, qty in qty_by_item.items()
	]


def hold_warehouse_stock(warehouse):
	"""Keep the warehouse lock until this request commits or rolls back."""
	lock_name = lock_warehouse_stock(warehouse)
	if not lock_name:
		return None
	held = set(getattr(frappe.local, "savor_stock_locks", set()) or set())
	if lock_name not in held:
		held.add(lock_name)
		frappe.local.savor_stock_locks = held
		frappe.db.after_commit.add(lambda name=lock_name: unlock_warehouse_stock(name))
		frappe.db.after_rollback.add(lambda name=lock_name: unlock_warehouse_stock(name))
	return lock_name


def assert_menu_stock_available(items, pos_profile, previous_items=None, invoice=None):
	"""Reject an order when the final invoice demand exceeds free shared stock."""
	warehouse = _warehouse_for_profile(pos_profile)
	hold_warehouse_stock(warehouse)
	requested, names = _requested_qty_by_item(items)
	reserved = reserved_component_demand(warehouse, exclude_invoice=invoice)
	demand = component_demand(requested)
	for code, needed in demand.items():
		available = max(_bin_qty(code, warehouse) - flt(reserved.get(code)), 0)
		if needed - available > 0.0001:
			item_name = names.get(code) or code
			frappe.throw(
				_("{0} stok tersisa {1}").format(item_name, flt(available)),
				frappe.ValidationError,
			)


@frappe.whitelist()
def get_menu_stock(pos_profile, items=None):
	from ury.ury.api.access import STAFF_ROLES, require_roles

	require_roles(STAFF_ROLES)
	profile_name = pos_profile if isinstance(pos_profile, str) else getattr(pos_profile, "name", None) or (pos_profile.get("name") if isinstance(pos_profile, dict) else None)
	if not profile_name:
		frappe.throw(_("Pengaturan kasir wajib diisi"))
	branch = frappe.db.get_value("POS Profile", profile_name, "branch")
	if not branch:
		frappe.throw(_("Pengaturan kasir belum terhubung ke cabang."))
	from ury.ury.api.access import assert_branch_access

	assert_branch_access(branch)
	warehouse = _warehouse_for_profile(profile_name)
	if isinstance(items, str):
		items = frappe.parse_json(items)

	reserved = reserved_component_demand(warehouse)
	result = []
	for item in items or []:
		code = item.get("item") or item.get("item_code") or item
		if isinstance(code, dict):
			code = code.get("item") or code.get("item_code")
		info = describe_item_stock(code, warehouse, reserved=reserved)
		info["item"] = code
		result.append(info)
	return result
