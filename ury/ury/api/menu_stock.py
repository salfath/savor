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
	return flt(frappe.db.get_value("Bin", {"item_code": item_code, "warehouse": warehouse}, "actual_qty"))


def _default_bom(item_code):
	return frappe.db.get_value("BOM", {"item": item_code, "is_active": 1, "is_default": 1, "docstatus": 1}, "name")


def get_available_qty(item_code, warehouse):
	"""Return available qty, or None when the item is not stock-tracked."""
	if not item_code:
		return None

	is_stock_item = frappe.db.get_value("Item", item_code, "is_stock_item")
	if is_stock_item:
		return max(_bin_qty(item_code, warehouse), 0)

	bom = _default_bom(item_code)
	if not bom:
		return None

	bom_qty = flt(frappe.db.get_value("BOM", bom, "quantity")) or 1
	ingredients = frappe.get_all(
		"BOM Item",
		filters={"parent": bom},
		fields=["item_code", "qty"],
	)
	if not ingredients:
		return None

	available_batches = None
	for ingredient in ingredients:
		needed = flt(ingredient.qty) / bom_qty
		if needed <= 0:
			continue
		possible = _bin_qty(ingredient.item_code, warehouse) / needed
		available_batches = possible if available_batches is None else min(available_batches, possible)

	if available_batches is None:
		return None
	return max(available_batches, 0)


def describe_item_stock(item_code, warehouse):
	available = get_available_qty(item_code, warehouse)
	tracked = available is not None
	return {
		"stock_tracked": 1 if tracked else 0,
		"stock_qty": available if tracked else None,
		"out_of_stock": 1 if tracked and available <= 0 else 0,
	}


def _requested_qty_by_item(items):
	qty_by_item = {}
	name_by_item = {}
	for item in items or []:
		code = item.get("item") or item.get("item_code")
		if not code:
			continue
		qty_by_item[code] = qty_by_item.get(code, 0) + flt(item.get("qty"))
		name_by_item[code] = item.get("item_name") or code
	return qty_by_item, name_by_item


def assert_menu_stock_available(items, pos_profile, previous_items=None):
	"""Reject an order when tracked stock cannot cover the requested quantity."""
	warehouse = _warehouse_for_profile(pos_profile)
	requested, names = _requested_qty_by_item(items)
	previous, _previous_names = _requested_qty_by_item(previous_items)

	for item_code, qty in requested.items():
		needed = qty - previous.get(item_code, 0)
		if needed <= 0:
			continue

		available = get_available_qty(item_code, warehouse)
		if available is None:
			continue
		if needed > available:
			item_name = names.get(item_code) or item_code
			frappe.throw(
				_("{0} stok tersisa {1}").format(item_name, flt(available)),
				frappe.ValidationError,
			)


@frappe.whitelist()
def get_menu_stock(pos_profile, items=None):
	warehouse = _warehouse_for_profile(pos_profile)
	if isinstance(items, str):
		items = frappe.parse_json(items)

	result = []
	for item in items or []:
		code = item.get("item") or item.get("item_code") or item
		if isinstance(code, dict):
			code = code.get("item") or code.get("item_code")
		info = describe_item_stock(code, warehouse)
		info["item"] = code
		result.append(info)
	return result
