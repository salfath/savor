# Copyright (c) 2026, Savor and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import add_days, nowdate


AUDIT_ITEM = "Savor Audit R4 Tea"
AUDIT_STOCK_ITEM = "Savor Audit R4 Rice"
AUDIT_BRANCH_A = "Savor Audit R4 A"
AUDIT_BRANCH_B = "Savor Audit R4 B"
AUDIT_WAREHOUSE_A = "Savor Audit R4 WH A"
AUDIT_WAREHOUSE_B = "Savor Audit R4 WH B"
AUDIT_PROFILE_A = "Savor Audit R4 POS A"
AUDIT_PROFILE_B = "Savor Audit R4 POS B"
AUDIT_RESTAURANT = "Savor Audit R4"
AUDIT_ROOM = "Savor Audit R4 Room"
AUDIT_USER_A = "audit.r4.a@example.com"
AUDIT_USER_B = "audit.r4.b@example.com"
AUDIT_USER_UNMAPPED = "audit.r4.unmapped@example.com"
AUDIT_SETUP_ARGS = {
	"language": "english",
	"country": "Indonesia",
	"timezone": "Asia/Jakarta",
	"currency": "IDR",
	"full_name": "Administrator",
	"email": "admin@example.com",
	"company_name": "Savor",
	"company_abbr": "SVR",
	"chart_of_accounts": "Standard",
	"fy_start_date": "2027-01-01",
	"fy_end_date": "2027-12-31",
}


def _fail(message):
	raise AssertionError(message)


def ensure_company():
	companies = frappe.get_all("Company", pluck="name")
	if companies:
		return companies[0]
	try:
		from frappe.desk.page.setup_wizard.setup_wizard import setup_complete as frappe_setup
		from erpnext.setup.setup_wizard.setup_wizard import setup_complete as erpnext_setup

		if not frappe.is_setup_complete():
			frappe_setup(AUDIT_SETUP_ARGS)
		if not frappe.db.exists("Company", "Savor"):
			erpnext_setup(frappe._dict(AUDIT_SETUP_ARGS))
	except Exception as exc:
		_fail(f"Gagal membuat company fixture: {exc}")
	if not frappe.db.exists("Company", "Savor"):
		_fail("Company fixture Savor tidak tersedia setelah setup.")
	return "Savor"


def ensure_fiscal_year():
	year = nowdate()[:4]
	if frappe.db.exists("Fiscal Year", year):
		return year
	doc = frappe.get_doc(
		{
			"doctype": "Fiscal Year",
			"year": year,
			"year_start_date": f"{year}-01-01",
			"year_end_date": f"{year}-12-31",
		}
	)
	doc.insert(ignore_permissions=True)
	return year


def _ensure_account(company, account_name, root_type, parent_candidates):
	existing = frappe.db.get_value("Account", {"account_name": account_name, "company": company}, "name")
	if existing:
		return existing
	parent = None
	for candidate in parent_candidates:
		parent = frappe.db.get_value("Account", {"account_name": candidate, "company": company, "is_group": 1}, "name")
		if parent:
			break
	if not parent:
		parent = frappe.db.get_value("Account", {"company": company, "root_type": root_type, "is_group": 1}, "name")
	if not parent:
		_fail(f"Akun induk {account_name} tidak ditemukan.")
	doc = frappe.get_doc(
		{
			"doctype": "Account",
			"account_name": account_name,
			"company": company,
			"parent_account": parent,
			"root_type": root_type,
			"account_type": "Tax" if root_type == "Liability" else None,
			"is_group": 0,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def ensure_restaurant_charges(company):
	restaurant = frappe.db.get_value("URY Restaurant", {"company": company}, "name") or frappe.db.get_value(
		"URY Restaurant", {}, "name"
	)
	if not restaurant:
		_fail("URY Restaurant fixture tidak tersedia.")
	service = _ensure_account(company, "Service Charge Audit", "Liability", ["Duties and Taxes", "Current Liabilities"])
	pbjt = _ensure_account(company, "PBJT Audit", "Liability", ["Duties and Taxes", "Current Liabilities"])
	frappe.db.set_value(
		"URY Restaurant",
		restaurant,
		{
			"service_charge_percent": 5,
			"pbjt_percent": 10,
			"service_charge_account": service,
			"pbjt_account": pbjt,
		},
	)
	return frappe._dict(name=restaurant, service=service, pbjt=pbjt)


def ensure_item(company, item_code, is_stock=0):
	if frappe.db.exists("Item", item_code):
		return item_code
	doc = frappe.get_doc(
		{
			"doctype": "Item",
			"item_code": item_code,
			"item_name": item_code,
			"item_group": "Consumable" if frappe.db.exists("Item Group", "Consumable") else "All Item Groups",
			"stock_uom": "Unit" if frappe.db.exists("UOM", "Unit") else "Nos",
			"is_stock_item": is_stock,
			"include_item_in_manufacturing": 0,
			"is_sales_item": 1,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def ensure_item_price(item_code, rate=20000):
	price_list = frappe.db.get_value("Price List", {"selling": 1, "enabled": 1}, "name") or "Standard Selling"
	if not frappe.db.exists("Price List", price_list):
		frappe.get_doc(
			{"doctype": "Price List", "price_list_name": price_list, "selling": 1, "enabled": 1, "currency": "IDR"}
		).insert(ignore_permissions=True)
	existing = frappe.db.get_value("Item Price", {"item_code": item_code, "price_list": price_list}, "name")
	if existing:
		return price_list
	frappe.get_doc(
		{
			"doctype": "Item Price",
			"item_code": item_code,
			"price_list": price_list,
			"price_list_rate": rate,
		}
	).insert(ignore_permissions=True)
	return price_list


def ensure_stock(item_code, warehouse, qty=5):
	"""Create a deterministic Bin balance used by the stock guard."""
	existing = frappe.db.get_value("Bin", {"item_code": item_code, "warehouse": warehouse}, "name")
	if existing:
		frappe.db.set_value("Bin", existing, "actual_qty", qty)
		return qty
	frappe.get_doc(
		{
			"doctype": "Bin",
			"item_code": item_code,
			"warehouse": warehouse,
			"actual_qty": qty,
			"stock_uom": frappe.db.get_value("Item", item_code, "stock_uom"),
		}
	).insert(ignore_permissions=True)
	return qty


def ensure_pos_opening(profile, user="Administrator"):
	existing = frappe.db.get_value(
		"POS Opening Entry",
		{"pos_profile": profile, "user": user, "status": "Open", "docstatus": 1},
		"name",
	)
	if existing:
		return existing
	company = frappe.db.get_value("POS Profile", profile, "company")
	doc = frappe.get_doc(
		{
			"doctype": "POS Opening Entry",
			"period_start_date": nowdate(),
			"posting_date": nowdate(),
			"company": company,
			"pos_profile": profile,
			"user": user,
			"balance_details": [
				{"mode_of_payment": row.mode_of_payment, "opening_amount": 0}
				for row in frappe.get_all("POS Payment Method", filters={"parent": profile}, fields=["mode_of_payment"])
			]
			or [{"mode_of_payment": "Cash", "opening_amount": 0}],
		}
	)
	doc.insert(ignore_permissions=True)
	doc.submit()
	return doc.name


def _company_account(company, candidates, extra_filters=None):
	for account_name in candidates:
		name = frappe.db.get_value("Account", {"company": company, "account_name": account_name, "is_group": 0}, "name")
		if name:
			return name
	filters = {"company": company, "is_group": 0}
	if extra_filters:
		filters.update(extra_filters)
	return frappe.db.get_value("Account", filters, "name")


def ensure_mode_of_payment(mode, company, account):
	if not frappe.db.exists("Mode of Payment", mode):
		frappe.get_doc(
			{
				"doctype": "Mode of Payment",
				"mode_of_payment": mode,
				"type": "Cash" if mode == "Cash" else "General",
				"enabled": 1,
			}
		).insert(ignore_permissions=True)
	existing = frappe.db.get_value(
		"Mode of Payment Account",
		{"parent": mode, "company": company},
		"name",
	)
	if not existing and account:
		doc = frappe.get_doc("Mode of Payment", mode)
		doc.append("accounts", {"company": company, "default_account": account})
		doc.save(ignore_permissions=True)
	return mode


def ensure_primary_profile(company):
	if not frappe.db.exists("Branch", AUDIT_BRANCH_A):
		frappe.get_doc(
			{"doctype": "Branch", "branch": AUDIT_BRANCH_A, "user": [{"user": "Administrator"}]}
		).insert(ignore_permissions=True)
	warehouse = (
		frappe.db.get_value("Warehouse", {"warehouse_name": AUDIT_WAREHOUSE_A, "company": company}, "name")
		or frappe.db.get_value("Warehouse", {"company": company, "is_group": 0}, "name")
	)
	if not warehouse:
		frappe.get_doc({"doctype": "Warehouse", "warehouse_name": AUDIT_WAREHOUSE_A, "company": company}).insert(
			ignore_permissions=True
		)
		warehouse = frappe.db.get_value("Warehouse", {"warehouse_name": AUDIT_WAREHOUSE_A, "company": company}, "name")
	if not warehouse:
		_fail("Gudang fixture outlet utama gagal dibuat.")
	if not frappe.db.exists("Customer", "Walk In"):
		frappe.get_doc(
			{
				"doctype": "Customer",
				"customer_name": "Walk In",
				"customer_type": "Individual",
				"customer_group": frappe.db.get_value("Customer Group", {"is_group": 0}, "name") or "Individual",
				"territory": frappe.db.get_value("Territory", {"is_group": 0}, "name") or "Indonesia",
			}
		).insert(ignore_permissions=True)
	if not frappe.db.exists("URY Room", AUDIT_ROOM):
		frappe.get_doc({"doctype": "URY Room", "name": AUDIT_ROOM, "branch": AUDIT_BRANCH_A}).insert(
			ignore_permissions=True
		)
	if not frappe.db.exists("URY Restaurant", AUDIT_RESTAURANT):
		frappe.get_doc(
			{
				"doctype": "URY Restaurant",
				"name": AUDIT_RESTAURANT,
				"company": company,
				"branch": AUDIT_BRANCH_A,
				"invoice_series_prefix": "R4-",
				"aggregator_series_prefix": "R4A-",
				"default_room": AUDIT_ROOM,
			}
		).insert(ignore_permissions=True)
	income = _company_account(company, ["Sales", "Sales Account"], {"root_type": "Income"})
	expense = _company_account(company, ["Cost of Goods Sold"], {"root_type": "Expense"})
	write_off = _company_account(company, ["Write Off"], {"root_type": "Expense"}) or expense
	cost_center = frappe.db.get_value("Cost Center", {"company": company, "is_group": 0}, "name")
	cash_account = _company_account(company, ["Cash"], {"account_type": "Cash"}) or _company_account(
		company, ["Cash"], {"root_type": "Asset"}
	)
	for mode in ("Cash", "Kartu", "QRIS"):
		ensure_mode_of_payment(mode, company, cash_account)
	price_list = frappe.db.get_value("Price List", {"selling": 1, "enabled": 1}, "name") or "Standard Selling"
	if not frappe.db.exists("POS Profile", AUDIT_PROFILE_A):
		doc = frappe.get_doc(
			{
				"doctype": "POS Profile",
				"name": AUDIT_PROFILE_A,
				"company": company,
				"warehouse": warehouse,
				"branch": AUDIT_BRANCH_A,
				"restaurant": AUDIT_RESTAURANT,
				"customer": "Walk In",
				"currency": "IDR",
				"selling_price_list": price_list,
				"income_account": income,
				"expense_account": expense,
				"cost_center": cost_center,
				"write_off_account": write_off,
				"write_off_cost_center": cost_center,
				"update_stock": 0,
				"payments": [
					{"mode_of_payment": "Cash", "default": 1},
					{"mode_of_payment": "Kartu", "default": 0},
					{"mode_of_payment": "QRIS", "default": 0},
				],
			}
		)
		if frappe.get_meta("POS Profile").has_field("custom_kot_naming_series"):
			doc.custom_kot_naming_series = "KOT-R4-"
		doc.insert(ignore_permissions=True)
	frappe.db.set_value(
		"POS Profile",
		AUDIT_PROFILE_A,
		{"branch": AUDIT_BRANCH_A, "warehouse": warehouse, "restaurant": AUDIT_RESTAURANT},
	)
	return AUDIT_PROFILE_A


def ensure_branch_profile(company, branch, warehouse, profile):
	if not frappe.db.exists("Branch", branch):
		frappe.get_doc(
			{
				"doctype": "Branch",
				"branch": branch,
				"user": [{"user": "Administrator"}],
			}
		).insert(ignore_permissions=True)
	warehouse_name = (
		frappe.db.get_value("Warehouse", warehouse, "name")
		or frappe.db.get_value("Warehouse", {"warehouse_name": warehouse, "company": company}, "name")
	)
	if not warehouse_name:
		frappe.get_doc(
			{
				"doctype": "Warehouse",
				"warehouse_name": warehouse,
				"company": company,
			}
		).insert(ignore_permissions=True)
		warehouse_name = frappe.db.get_value("Warehouse", {"warehouse_name": warehouse, "company": company}, "name")
	if not warehouse_name:
		_fail("Gudang outlet kedua gagal dibuat.")
	if not frappe.db.exists("POS Profile", profile):
		source = frappe.db.get_value("POS Profile", {}, "name")
		if not source:
			_fail("POS Profile sumber tidak tersedia untuk outlet kedua.")
		src = frappe.get_doc("POS Profile", source)
		doc = frappe.copy_doc(src)
		doc.name = profile
		doc.branch = branch
		doc.warehouse = warehouse_name
		doc.set("applicable_for_users", [])
		doc.insert(ignore_permissions=True)
	frappe.db.set_value("POS Profile", profile, {"branch": branch, "warehouse": warehouse_name})
	warehouse = warehouse_name
	return frappe.db.get_value("POS Profile", profile, ["name", "warehouse", "branch", "company", "customer"], as_dict=True)


def ensure_user(email, role, branch=None):
	if not frappe.db.exists("User", email):
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": email.split("@")[0],
				"send_welcome_email": 0,
				"user_type": "System User",
			}
		)
		user.insert(ignore_permissions=True)
	user = frappe.get_doc("User", email)
	user.add_roles(role)
	if role == "URY Cashier":
		user.add_roles("URY Manager")
	if branch:
		branch_doc = frappe.get_doc("Branch", branch)
		if not any(row.user == email for row in branch_doc.get("user") or []):
			branch_doc.append("user", {"user": email})
			branch_doc.save(ignore_permissions=True)
	return email


def ensure_audit_fixtures():
	company = ensure_company()
	ensure_fiscal_year()
	profile_name = frappe.db.get_value("POS Profile", {"name": ["not like", "Savor Audit R4%"]}, "name")
	if not profile_name:
		profile_name = ensure_primary_profile(company)
	profile = (
		frappe.db.get_value(
			"POS Profile",
			profile_name,
			["name", "company", "branch", "warehouse", "customer", "restaurant"],
			as_dict=True,
		)
		if profile_name
		else None
	)
	if not profile:
		_fail("POS Profile fixture wajib ada dan tidak boleh di-skip.")
	if frappe.get_meta("POS Profile").has_field("custom_kot_naming_series") and not frappe.db.get_value(
		"POS Profile", profile.name, "custom_kot_naming_series"
	):
		frappe.db.set_value("POS Profile", profile.name, "custom_kot_naming_series", "KOT-R4-")
	if not profile.warehouse:
		_fail("Gudang POS Profile wajib diisi.")
	charges = ensure_restaurant_charges(company)
	item = ensure_item(company, AUDIT_ITEM, 0)
	stock_item = ensure_item(company, AUDIT_STOCK_ITEM, 1)
	price_list = ensure_item_price(item)
	ensure_item_price(stock_item, 15000)
	ensure_stock(stock_item, profile.warehouse, 5)
	ensure_pos_opening(profile.name)
	branch_b = ensure_branch_profile(
		company,
		AUDIT_BRANCH_B,
		AUDIT_WAREHOUSE_B,
		AUDIT_PROFILE_B,
	)
	ensure_pos_opening(branch_b.name)
	if profile.branch:
		ensure_user(AUDIT_USER_A, "URY Cashier", profile.branch)
	ensure_user(AUDIT_USER_B, "URY Cashier", AUDIT_BRANCH_B)
	ensure_user(AUDIT_USER_UNMAPPED, "URY Cashier")
	production = ensure_production(profile)
	return frappe._dict(
		company=company,
		profile=profile,
		item=item,
		stock_item=stock_item,
		price_list=price_list,
		charges=charges,
		profile_b=branch_b,
		production=production,
	)


def ensure_production(profile):
	item_group = frappe.db.get_value("Item", AUDIT_ITEM, "item_group") or "Consumable"
	name = f"Savor Audit R4 Kitchen {profile.branch or 'A'}"
	if frappe.db.exists("URY Production Unit", name):
		return name
	doc = frappe.get_doc(
		{
			"doctype": "URY Production Unit",
			"production": name,
			"pos_profile": profile.name,
			"item_groups": [{"item_group": item_group}],
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def make_pos_invoice(fixtures, qty=1, discount=0, payments=None, branch=None, profile=None, item=None):
	profile = profile or fixtures.profile
	item = item or fixtures.item
	invoice = frappe.new_doc("POS Invoice")
	invoice.company = fixtures.company
	invoice.pos_profile = profile.name if hasattr(profile, "name") else profile
	invoice.customer = getattr(profile, "customer", None) or fixtures.profile.customer or "Walk In"
	profile_name = profile.name if hasattr(profile, "name") else profile
	invoice.branch = branch or frappe.db.get_value("POS Profile", profile_name, "branch") or fixtures.profile.branch
	invoice.is_pos = 1
	invoice.update_stock = 0
	invoice.selling_price_list = fixtures.price_list
	invoice.append("items", {"item_code": item, "qty": qty, "rate": 20000})
	if discount:
		invoice.additional_discount_percentage = discount
	from ury.ury.api.bill_charges import apply_restaurant_charges

	apply_restaurant_charges(invoice)
	invoice.calculate_taxes_and_totals()
	payable = invoice.rounded_total or invoice.grand_total
	invoice.set("payments", [])
	for row in payments or [{"mode_of_payment": "Cash", "amount": payable}]:
		invoice.append("payments", row)
	invoice.insert(ignore_permissions=True)
	return invoice
