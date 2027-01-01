import unittest

from ury.ury.print_paper import paper_defaults, resolve_paper_setting


class TestPrintPaper(unittest.TestCase):
	def test_58mm_keeps_old_savor_defaults(self):
		self.assertEqual(
			paper_defaults("58"),
			{"paper_width": "58", "font_size": "small", "table_width": 20, "total_line": 32},
		)

	def test_80mm_widens_table_and_separator(self):
		self.assertEqual(paper_defaults("80")["table_width"], 32)
		self.assertEqual(paper_defaults("80")["total_line"], 48)

	def test_unknown_width_falls_back_to_58mm(self):
		self.assertEqual(paper_defaults("A4")["paper_width"], "58")

	def test_custom_metrics_override_defaults(self):
		setting = resolve_paper_setting("58", "normal", 18, 30)
		self.assertEqual(setting["font_size"], "normal")
		self.assertEqual(setting["table_width"], 18)
		self.assertEqual(setting["total_line"], 30)
