from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from ury.setup_customizations import get_custom_fields


def execute():
	fields = get_custom_fields()
	create_custom_fields(
		{
			"POS Invoice": [
				field for field in fields["POS Invoice"] if field["fieldname"] == "custom_bill_mode"
			],
			"POS Profile": [
				field for field in fields["POS Profile"] if field["fieldname"] == "custom_bill_mode"
			],
		}
	)
