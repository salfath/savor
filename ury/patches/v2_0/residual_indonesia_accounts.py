import frappe


def _ensure_tax_account(company, account_name):
	abbr = frappe.db.get_value("Company", company, "abbr")
	if not abbr:
		return
	full_name = f"{account_name} - {abbr}"
	if frappe.db.exists("Account", full_name):
		return full_name

	parent = frappe.db.get_value(
		"Account",
		{"company": company, "account_name": "Duties and Taxes", "is_group": 1},
		"name",
	)
	if not parent:
		return None

	frappe.get_doc(
		{
			"doctype": "Account",
			"account_name": account_name,
			"parent_account": parent,
			"company": company,
			"account_type": "Tax",
			"is_group": 0,
		}
	).insert(ignore_permissions=True)
	return full_name


def execute():
	if frappe.db.exists("Mode of Payment", "QRIS"):
		frappe.db.set_value("Mode of Payment", "QRIS", "type", "Bank")

	for company in frappe.get_all("Company", pluck="name"):
		service_account = _ensure_tax_account(company, "Service Charge")
		pbjt_account = _ensure_tax_account(company, "PBJT")
		if not frappe.db.has_column("URY Restaurant", "service_charge_account"):
			continue
		for restaurant in frappe.get_all("URY Restaurant", filters={"company": company}, pluck="name"):
			values = {}
			if service_account and not frappe.db.get_value("URY Restaurant", restaurant, "service_charge_account"):
				values["service_charge_account"] = service_account
			if pbjt_account and not frappe.db.get_value("URY Restaurant", restaurant, "pbjt_account"):
				values["pbjt_account"] = pbjt_account
			if values:
				frappe.db.set_value("URY Restaurant", restaurant, values)
