import frappe
from frappe import _

DASHBOARD_ROLES = {
	"Administrator",
	"System Manager",
	"URY Admin",
	"URY Manager",
	"URY Cashier",
	"URY Captain",
}


def _require_staff():
	if frappe.session.user == "Guest":
		frappe.throw(_("Not permitted"), frappe.PermissionError)

	if not DASHBOARD_ROLES.intersection(frappe.get_roles()):
		frappe.throw(_("Not permitted"), frappe.PermissionError)


def _normalize_branch(branch):
	from ury.ury.api.access import resolve_branch

	return resolve_branch(branch, allow_all=True)


def _sales_summary(branch):
	if not frappe.db.exists("DocType", "POS Invoice"):
		return 0, 0

	if branch:
		result = frappe.db.sql(
			"""
			SELECT
				COUNT(b.`name`) AS total_invoices,
				ROUND(SUM(b.`grand_total`), 2) AS grand_total
			FROM `tabPOS Invoice` b
			LEFT JOIN `tabURY Report Settings` rs ON (rs.`branch` = %(branch)s)
			WHERE
				b.`branch` = %(branch)s
				AND b.`docstatus` = 1
				AND b.`status` IN ("Consolidated", "Paid")
				AND (
					((rs.`hours` IS NULL OR rs.`hours` = 0) AND b.`posting_date` = curdate())
					OR (rs.`hours` > 0 AND TIMESTAMP(b.`posting_date`, b.`posting_time`) <= TIMESTAMP(DATE_ADD(curdate(), INTERVAL 1 DAY), CONCAT(LPAD(rs.`hours`, 2, '0'), ':00:00')) AND TIMESTAMP(b.`posting_date`, b.`posting_time`) >= TIMESTAMP(curdate(), CONCAT(LPAD(rs.`hours`, 2, '0'), ':00:00')))
					OR (rs.`branch` IS NULL AND b.`posting_date` = curdate())
				)
			""",
			{"branch": branch},
			as_dict=True,
		)[0]
	else:
		result = frappe.db.sql(
			"""
			SELECT
				COUNT(b.`name`) AS total_invoices,
				ROUND(SUM(b.`grand_total`), 2) AS grand_total
			FROM `tabPOS Invoice` b
			LEFT JOIN `tabURY Report Settings` rs ON (rs.`branch` IS NULL)
			WHERE
				b.`docstatus` = 1
				AND b.`status` IN ("Consolidated", "Paid")
				AND (
					((rs.`hours` IS NULL OR rs.`hours` = 0) AND b.`posting_date` = curdate())
					OR (rs.`hours` > 0 AND TIMESTAMP(b.`posting_date`, b.`posting_time`) <= TIMESTAMP(DATE_ADD(curdate(), INTERVAL 1 DAY), CONCAT(LPAD(rs.`hours`, 2, '0'), ':00:00')) AND TIMESTAMP(b.`posting_date`, b.`posting_time`) >= TIMESTAMP(curdate(), CONCAT(LPAD(rs.`hours`, 2, '0'), ':00:00')))
					OR (rs.`branch` IS NULL AND b.`posting_date` = curdate())
				)
			""",
			{},
			as_dict=True,
		)[0]

	return (result.grand_total or 0), (result.total_invoices or 0)


def _table_counts(branch):
	if not frappe.db.exists("DocType", "URY Table"):
		return 0, 0

	table_filters = {}
	if branch:
		table_filters["branch"] = branch

	occupied_filters = table_filters.copy()
	occupied_filters["occupied"] = 1
	return (
		frappe.db.count("URY Table", occupied_filters),
		frappe.db.count("URY Table", table_filters),
	)


def _pending_kitchen_orders(branch):
	if not frappe.db.exists("DocType", "URY KOT"):
		return 0

	kot_filters = {"docstatus": 1, "order_status": ("in", ["Ready For Prepare"])}
	if branch:
		kot_filters["branch"] = branch
	return frappe.db.count("URY KOT", kot_filters)


def _active_cashiers(branch):
	if not frappe.db.exists("DocType", "POS Opening Entry"):
		return 0

	filters = {"status": "Open", "docstatus": 1}
	if branch:
		filters["branch"] = branch
	return frappe.db.count("POS Opening Entry", filters)


def _total_menu_items(branch):
	if frappe.db.exists("DocType", "URY Menu") and frappe.db.exists("DocType", "URY Menu Item"):
		menu_filters = {"enabled": 1}
		if branch:
			menu_filters["branch"] = branch
		menus = frappe.get_all("URY Menu", filters=menu_filters, pluck="name")
		if menus:
			return frappe.db.count(
				"URY Menu Item",
				{"parent": ("in", menus), "disabled": 0},
			)

	if frappe.db.exists("DocType", "Item"):
		return frappe.db.count("Item", {"disabled": 0, "is_sales_item": 1})
	return 0


@frappe.whitelist()
def get_dashboard_summary(branch=None):
	_require_staff()
	branch = _normalize_branch(branch)

	today_sales, today_orders = _sales_summary(branch)
	avg_order_value = round(today_sales / today_orders, 2) if today_orders else 0
	occupied_tables, total_tables = _table_counts(branch)

	return {
		"today_sales": today_sales,
		"today_orders": today_orders,
		"occupied_tables": occupied_tables,
		"total_tables": total_tables,
		"avg_order_value": avg_order_value,
		"active_cashiers": _active_cashiers(branch),
		"pending_kitchen_orders": _pending_kitchen_orders(branch),
		"total_menu_items": _total_menu_items(branch),
	}


@frappe.whitelist()
def get_dashboard_charts(branch=None):
	_require_staff()
	_normalize_branch(branch)
	return {
		"sales_trend": [],
		"hourly_sales": [],
		"payment_methods": [],
		"order_types": [],
		"top_items": [],
		"revenue_by_branch": [],
		"sales_by_course": [],
	}


@frappe.whitelist()
def get_recent_transactions(branch=None, limit=10):
	_require_staff()
	branch = _normalize_branch(branch)

	try:
		limit = int(limit)
	except (TypeError, ValueError):
		limit = 10
	limit = max(1, min(limit, 100))

	if not frappe.db.exists("DocType", "POS Invoice"):
		return []

	filters = {"docstatus": ["in", [0, 1]]}
	if branch:
		filters["branch"] = branch

	try:
		invoices = frappe.get_all(
			"POS Invoice",
			filters=filters,
			fields=[
				"name",
				"customer",
				"posting_date",
				"posting_time",
				"grand_total",
				"status",
				"order_type",
				"restaurant_table",
				"owner as cashier",
			],
			order_by="creation desc",
			limit=limit,
		)
		for inv in invoices:
			if not inv.get("status"):
				inv["status"] = "Draft" if inv.get("docstatus") == 0 else "Paid"
			if not inv.get("order_type"):
				inv["order_type"] = "Dine In"
		return invoices
	except Exception as e:
		frappe.log_error(f"Error in get_recent_transactions: {str(e)}")
		return []


MODULE_RECORD_FIELDS = {
	"URY Menu": ["name", "menu_name", "branch", "enabled"],
	"URY Room": ["name", "branch", "room_name", "room_type", "kot_printing", "print_format", "block_takeaway"],
	"URY Menu Course": ["name"],
	"Branch": ["name"],
	"Item": ["name", "item_name", "standard_rate", "image"],
	"User": ["name", "email", "first_name", "last_name", "full_name", "user_type", "enabled"],
	"URY Table": [
		"name",
		"no_of_seats",
		"minimum_seating",
		"restaurant",
		"restaurant_room",
		"branch",
		"table_shape",
		"is_take_away",
		"occupied",
	],
	"Item Group": ["name", "item_group_name"],
	"URY Production Unit": ["name", "production", "branch"],
}
UNSCOPED_CATALOG = {"Item", "Item Group", "URY Menu Course"}


@frappe.whitelist()
def get_module_records(doctype, branch=None):
	from ury.ury.api.access import MANAGER_ROLES, is_central_user, require_roles, user_branches

	require_roles(MANAGER_ROLES)
	if doctype not in MODULE_RECORD_FIELDS:
		frappe.throw(_("Jenis data ini tidak boleh dibuka dari dasbor."), frappe.PermissionError)
	if not frappe.db.exists("DocType", doctype):
		return []

	branch = _normalize_branch(branch)
	fields = MODULE_RECORD_FIELDS[doctype]
	filters = {}

	if doctype == "User":
		allowed_branches = [branch] if branch else user_branches()
		if not is_central_user() and not allowed_branches:
			frappe.throw(_("Akun ini belum terhubung ke cabang."), frappe.PermissionError)
		if not (is_central_user() and not branch):
			user_names = frappe.db.sql(
				"""
				select distinct a.user
				from `tabURY User` a
				inner join `tabBranch` b on a.parent = b.name
				where b.branch in %(branches)s
				""",
				{"branches": allowed_branches or [""]},
			)
			names = [row[0] for row in user_names if row and row[0]]
			if not is_central_user():
				filters["name"] = ["in", names or [""]]
	elif doctype == "Branch":
		if branch:
			filters["name"] = branch
		elif not is_central_user():
			filters["name"] = ["in", user_branches() or [""]]
	elif doctype in UNSCOPED_CATALOG:
		pass
	else:
		if not branch and not is_central_user():
			frappe.throw(_("Data ini harus dibatasi per cabang."), frappe.PermissionError)
		if branch:
			meta = frappe.get_meta(doctype)
			if meta.has_field("branch"):
				filters["branch"] = branch
			elif meta.has_field("custom_branch"):
				filters["custom_branch"] = branch
			else:
				frappe.throw(_("Data ini tidak dapat dibatasi per cabang."), frappe.PermissionError)

	records = frappe.get_all(doctype, filters=filters, fields=fields)
	if doctype == "User":
		for record in records:
			record["roles"] = frappe.get_all("Has Role", filters={"parent": record.name}, fields=["role"])
	return records
