import frappe

no_cache = 1


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=/kerja"
		raise frappe.Redirect
	context.full_name = frappe.utils.get_fullname(frappe.session.user)
	context.no_cache = 1
	return context
