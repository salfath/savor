from urllib.parse import quote

import frappe


def guest_login_location(default_path, allowed_prefixes):
	"""Keep the original station path so login returns to the same screen."""
	path = default_path
	query = ""
	request = getattr(frappe.local, "request", None)
	raw = getattr(request, "path", None) if request else None
	if raw:
		if not raw.startswith("/"):
			raw = "/" + raw
		if any(raw == prefix or raw.startswith(prefix + "/") for prefix in allowed_prefixes):
			path = raw
			raw_query = getattr(request, "query_string", None) or ""
			if isinstance(raw_query, bytes):
				raw_query = raw_query.decode("utf-8", "replace")
			query = raw_query
	location = quote(path, safe="/")
	if query:
		location = f"{location}?{quote(query, safe='=')}"
	return "/login?redirect-to=" + location
