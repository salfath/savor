PAPER_DEFAULTS = {
	"58": {"paper_width": "58", "font_size": "small", "table_width": 20, "total_line": 32},
	"80": {"paper_width": "80", "font_size": "small", "table_width": 32, "total_line": 48},
}


def paper_defaults(paper_width=None):
	"""Return the tested 58mm defaults from the old Savor print setting."""
	width = "80" if str(paper_width or "") == "80" else "58"
	return dict(PAPER_DEFAULTS[width])


def resolve_paper_setting(paper_width=None, font_size=None, table_width=None, total_line=None):
	setting = paper_defaults(paper_width)
	if font_size in ("small", "normal"):
		setting["font_size"] = font_size
	try:
		width = int(table_width)
		if width > 0:
			setting["table_width"] = width
	except (TypeError, ValueError):
		pass
	try:
		lines = int(total_line)
		if lines > 0:
			setting["total_line"] = lines
	except (TypeError, ValueError):
		pass
	return setting
