# Copyright (c) 2026, Savor and contributors
# For license information, please see license.txt

import frappe
from frappe import _

CENTRAL_ROLES = {"Administrator", "System Manager", "URY Admin"}
MANAGER_ROLES = CENTRAL_ROLES | {"URY Manager"}
CASHIER_ROLES = MANAGER_ROLES | {"URY Cashier"}
STAFF_ROLES = CASHIER_ROLES | {"URY Captain"}


def _roles():
	return set(frappe.get_roles())


def is_central_user(user=None):
	user = user or frappe.session.user
	if user == "Administrator":
		return True
	return bool(CENTRAL_ROLES.intersection(frappe.get_roles(user)))


def require_login():
	if frappe.session.user == "Guest":
		frappe.throw(_("Not permitted"), frappe.PermissionError)


def require_roles(allowed, message=None):
	require_login()
	if frappe.session.user == "Administrator":
		return
	if not allowed.intersection(_roles()):
		frappe.throw(message or _("Not permitted"), frappe.PermissionError)


def user_branches(user=None):
	user = user or frappe.session.user
	if is_central_user(user):
		return frappe.get_all("Branch", pluck="name")
	rows = frappe.db.sql(
		"""
		SELECT b.branch
		FROM `tabURY User` AS a
		INNER JOIN `tabBranch` AS b ON a.parent = b.name
		WHERE a.user = %s
		""",
		user,
		as_dict=True,
	)
	return [row.branch for row in rows if row and row.get("branch")]


def resolve_branch(branch, allow_all=False):
	"""Return a branch the current user may read, or None for central all-branch views."""
	require_login()
	requested = None if branch in (None, "", "all") else branch
	allowed = user_branches()

	if is_central_user():
		if requested:
			return requested
		return None if allow_all else (allowed[0] if allowed else None)

	if not allowed:
		frappe.throw(_("Akun ini belum terhubung ke cabang."), frappe.PermissionError)

	if requested:
		if requested not in allowed:
			frappe.throw(_("Anda tidak berhak melihat cabang ini."), frappe.PermissionError)
		return requested

	if allow_all and len(allowed) == 1:
		return allowed[0]
	if allow_all:
		frappe.throw(_("Pilih cabang yang menjadi tanggung jawab Anda."), frappe.PermissionError)
	return allowed[0]


def assert_branch_access(branch):
	if not branch or branch == "all":
		frappe.throw(_("Pilih cabang terlebih dahulu"))
	resolve_branch(branch, allow_all=False)
	return branch


def authorize_manager_branch(branch, required=False):
	"""Scope manager reports. Central admins may omit branch; outlet roles may not span other outlets."""
	require_roles(MANAGER_ROLES)
	requested = None if branch in (None, "", "all") else branch
	if is_central_user():
		if required and not requested:
			frappe.throw(_("Pilih cabang terlebih dahulu"))
		return requested
	if required or requested:
		return assert_branch_access(requested or "")
	return resolve_branch(None, allow_all=True)


def assert_invoice_access(invoice, allowed_roles=None):
	require_roles(allowed_roles or CASHIER_ROLES, _("Hanya kasir yang dapat membuka tagihan ini."))
	if not invoice or not frappe.db.exists("POS Invoice", invoice):
		frappe.throw(_("Tagihan tidak ditemukan"))
	branch = frappe.db.get_value("POS Invoice", invoice, "branch")
	if branch:
		assert_branch_access(branch)
	elif not is_central_user():
		frappe.throw(_("Tagihan ini tidak terhubung ke cabang Anda."), frappe.PermissionError)
	return invoice
