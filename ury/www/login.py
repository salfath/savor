import frappe
from frappe.www.login import get_context as frappe_login_context

no_cache = True


def get_context(context):
	if frappe.session.user != "Guest":
		frappe.local.flags.redirect_location = "/kerja"
		raise frappe.Redirect
	frappe_login_context(context)
	context.no_cache = 1
	return context
