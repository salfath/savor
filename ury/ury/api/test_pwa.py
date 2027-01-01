import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from ury.ury.pwa import SW_ROUTES, ServiceWorkerRenderer


APP_ROOT = Path(__file__).resolve().parents[2]
PUBLIC = APP_ROOT / "public" / "savor"


class TestPwaAssets(unittest.TestCase):
	def test_service_worker_routes(self):
		self.assertEqual(SW_ROUTES["pos/sw.js"][1], "/pos/")
		self.assertEqual(SW_ROUTES["mosaic/sw.js"][1], "/mosaic/")

	def test_renderer_matches_pos_and_mosaic_workers(self):
		self.assertTrue(ServiceWorkerRenderer(path="/pos/sw.js").can_render())
		self.assertTrue(ServiceWorkerRenderer(path="/mosaic/sw.js").can_render())
		self.assertFalse(ServiceWorkerRenderer(path="/pos/order").can_render())

	def test_renderer_uses_original_request_path(self):
		renderer = ServiceWorkerRenderer(path="pos")
		request = SimpleNamespace(path="/pos/sw.js")
		with patch("ury.ury.pwa.frappe.local", SimpleNamespace(request=request)):
			self.assertTrue(renderer.can_render())

	def test_hooks_use_frappe_page_renderer(self):
		hooks = (APP_ROOT / "hooks.py").read_text(encoding="utf-8")
		self.assertIn("page_renderer = [", hooks)
		self.assertIn("ury.ury.pwa.ServiceWorkerRenderer", hooks)
		self.assertNotIn("page_renderers = [", hooks)

	def test_manifests_are_installable(self):
		for name, start, scope in (
			("pos.webmanifest", "/pos", "/pos/"),
			("captain.webmanifest", "/pos/order", "/pos/"),
			("mosaic.webmanifest", "/mosaic", "/mosaic/"),
		):
			data = json.loads((PUBLIC / name).read_text(encoding="utf-8"))
			self.assertEqual(data["start_url"], start)
			self.assertEqual(data["scope"], scope)
			self.assertEqual(data["display"], "standalone")
			self.assertTrue(data["icons"])

	def test_service_worker_scripts_exist(self):
		for filename in ("pos-sw.js", "mosaic-sw.js"):
			text = (PUBLIC / filename).read_text(encoding="utf-8")
			self.assertIn("skipWaiting", text)
			self.assertIn("/assets/", text)
