# Copyright (c) 2026, Savor and contributors
# For license information, please see license.txt

import frappe

from ury.ury.api.access import is_central_user, user_branches


def _branch_list_sql():
	branches = user_branches()
	if not branches:
		return "1=0"
	escaped = ", ".join(frappe.db.escape(branch) for branch in branches)
	return escaped


def pos_invoice_query(user):
	if not user or user == "Guest":
		return "1=0"
	if user == "Administrator" or is_central_user():
		return ""
	return f"`tabPOS Invoice`.`branch` in ({_branch_list_sql()})"


def pos_invoice_has_permission(doc, ptype=None, user=None):
	if is_central_user():
		return True
	branch = doc.get("branch") if hasattr(doc, "get") else getattr(doc, "branch", None)
	if not branch:
		return False
	return branch in user_branches()


def qris_payment_query(user):
	if not user or user == "Guest":
		return "1=0"
	if user == "Administrator" or is_central_user():
		return ""
	return (
		"`tabURY QRIS Payment`.`invoice` in ("
		"select `name` from `tabPOS Invoice` "
		f"where `branch` in ({_branch_list_sql()})"
		")"
	)


def qris_payment_has_permission(doc, ptype=None, user=None):
	if is_central_user():
		return True
	invoice = doc.get("invoice") if hasattr(doc, "get") else getattr(doc, "invoice", None)
	if not invoice:
		return False
	branch = frappe.db.get_value("POS Invoice", invoice, "branch")
	if not branch:
		return False
	return branch in user_branches()
