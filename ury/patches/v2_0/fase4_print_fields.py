from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from ury.setup_customizations import get_custom_fields

PRINT_FIELDS = {
	"custom_paper_width",
	"custom_print_font_size",
	"custom_print_table_width",
	"custom_print_total_line",
}


def execute():
	fields = get_custom_fields()
	create_custom_fields(
		{
			"POS Profile": [
				field for field in fields["POS Profile"] if field["fieldname"] in PRINT_FIELDS
			],
		}
	)
