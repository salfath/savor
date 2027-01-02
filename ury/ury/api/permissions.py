# Copyright (c) 2026, Savor and contributors
# For license information, please see license.txt

import frappe

from ury.ury.api.access import is_central_user, user_branches


def _deny():
	return "1=0"


def _branch_in_sql(user, column):
	branches = [branch for branch in user_branches(user) if branch]
	if not branches:
		return _deny()
	escaped = ", ".join(frappe.db.escape(branch) for branch in branches)
	return f"{column} in ({escaped})"


def pos_invoice_query(user):
	if not user or user == "Guest":
		return _deny()
	if user == "Administrator" or is_central_user(user):
		return ""
	return _branch_in_sql(user, "`tabPOS Invoice`.`branch`")


def pos_invoice_has_permission(doc, ptype=None, user=None):
	user = user or frappe.session.user
	if not user or user == "Guest":
		return False
	if user == "Administrator" or is_central_user(user):
		return True
	branch = doc.get("branch") if hasattr(doc, "get") else getattr(doc, "branch", None)
	if not branch:
		return False
	allowed = user_branches(user)
	if not allowed:
		return False
	return branch in allowed


def qris_payment_query(user):
	if not user or user == "Guest":
		return _deny()
	if user == "Administrator" or is_central_user(user):
		return ""
	branch_sql = _branch_in_sql(user, "`branch`")
	if branch_sql == _deny():
		return _deny()
	return (
		"`tabURY QRIS Payment`.`invoice` in ("
		"select `name` from `tabPOS Invoice` "
		f"where {branch_sql}"
		")"
	)


def qris_payment_has_permission(doc, ptype=None, user=None):
	user = user or frappe.session.user
	if not user or user == "Guest":
		return False
	if user == "Administrator" or is_central_user(user):
		return True
	invoice = doc.get("invoice") if hasattr(doc, "get") else getattr(doc, "invoice", None)
	if not invoice:
		return False
	branch = frappe.db.get_value("POS Invoice", invoice, "branch")
	if not branch:
		return False
	allowed = user_branches(user)
	if not allowed:
		return False
	return branch in allowed
