import json
import unittest
from pathlib import Path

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
