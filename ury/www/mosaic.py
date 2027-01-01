import frappe

from ury.ury.login_redirect import guest_login_location

no_cache = 1


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = guest_login_location("/mosaic", ("/mosaic",))
		raise frappe.Redirect
	csrf_token = frappe.sessions.get_csrf_token()
	frappe.db.commit()
	context.csrf_token = csrf_token
	return context
