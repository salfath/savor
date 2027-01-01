from pathlib import Path

import frappe
from frappe.website.page_renderers.base_renderer import BaseRenderer
from werkzeug.wrappers import Response

SW_ROUTES = {
	"pos/sw.js": ("pos-sw.js", "/pos/"),
	"mosaic/sw.js": ("mosaic-sw.js", "/mosaic/"),
}


class ServiceWorkerRenderer(BaseRenderer):
	def can_render(self):
		return self.path in SW_ROUTES

	def render(self):
		filename, scope = SW_ROUTES[self.path]
		script_path = Path(frappe.get_app_path("ury", "public", "savor", filename))
		body = script_path.read_text(encoding="utf-8")
		return Response(
			body,
			mimetype="application/javascript",
			headers={
				"Service-Worker-Allowed": scope,
				"Cache-Control": "no-cache",
			},
		)
