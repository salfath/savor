import frappe
from frappe import _

import base64
import os

from pypdf import PdfWriter
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from ury.ury.doctype.ury_order.ury_order import release_merge_cluster_tables
from ury.ury_pos.api import getBranch

no_cache = 1

base_template_path = "www/printview.html"
standard_format = "templates/print_formats/standard.html"

from frappe.www.printview import validate_print_permission


@frappe.whitelist()
def network_printing(
    doctype,
    name,
    printer_setting,
    print_format=None,
    doc=None,
    no_letterhead=0,
):
    validate_print_permission(frappe.get_doc(doctype, name))

    try:
        print_settings = frappe.get_doc("Network Printer Settings", printer_setting)

        try:
            import cups
        except ImportError:
            return "Failed to import cups"

        try:
            cups.setServer(print_settings.server_ip)
            cups.setPort(print_settings.port)
            conn = cups.Connection()
        except Exception as e:
            return f"Failed to connect to the printer: {str(e)}"

        try:
            output = PdfWriter()
            output = frappe.get_print(
                doctype,
                name,
                print_format,
                doc=doc,
                no_letterhead=no_letterhead,
                as_pdf=True,
                output=output,
            )
            file_path = os.path.join(
                "/", "tmp", f"frappe-pdf-{frappe.generate_hash()}.pdf"
            )
            try:
                with open(file_path, "wb") as f:
                    output.write(f)
                conn.printFile(print_settings.printer_name, file_path, name, {})

                restaurant_table, invoice_printed, name = frappe.db.get_value(
                    "POS Invoice", name, ["restaurant_table", "invoice_printed", "name"]
                )

                if restaurant_table and invoice_printed == 0:
                    frappe.db.set_value("POS Invoice", name, "invoice_printed", 1)
                    release_merge_cluster_tables(restaurant_table)
                else:
                    frappe.db.set_value("POS Invoice", name, "invoice_printed", 1)

                return "Success"
            finally:
                if os.path.exists(file_path):
                    os.remove(file_path)
        except Exception as e:
            return f"Failed to print: {str(e)}"
    except Exception as e:
        import traceback

        traceback.print_exc()  # Print the full traceback for debugging
        return f"An error occurred: {str(e)}"


@frappe.whitelist()
def select_network_printer(pos_profile, invoice_id):
    invoice_doc = frappe.get_doc("POS Invoice", invoice_id)
    if not frappe.has_permission("POS Invoice", "write", doc=invoice_doc):
        frappe.throw(_("Not permitted to print this invoice"), frappe.PermissionError)

    table = frappe.db.get_value("POS Invoice", invoice_id, "restaurant_table")
    print_format = frappe.db.get_value("POS Profile", pos_profile, "print_format")

    if table:
        room = frappe.db.get_value("URY Table", table, "restaurant_room")
        room_bill_printers = frappe.get_all(
            "URY Printer Settings",
            filters={"parent": room, "parenttype": "URY Room", "bill": 1},
            pluck="printer",
            order_by="idx"
        )
        if room_bill_printers:
            for printer in room_bill_printers:
                print = network_printing(
                    "POS Invoice", invoice_id, printer, print_format
                )
            return print

    else:
        pos_bill_printers = frappe.get_all(
            "URY Printer Settings",
            filters={"parent": pos_profile, "parenttype": "POS Profile", "bill": 1},
            pluck="printer",
            order_by="idx"
        )
        if pos_bill_printers:
            for printer in pos_bill_printers:
                print = network_printing(
                    "POS Invoice", invoice_id, printer, print_format
                )
            return print


@frappe.whitelist()
def qz_print_update(invoice):
    try:
        invoice_doc = frappe.get_doc("POS Invoice", invoice)
        if not frappe.has_permission("POS Invoice", "write", doc=invoice_doc):
            frappe.throw(_("Not permitted to print this invoice"), frappe.PermissionError)

        table = frappe.db.get_value("POS Invoice", invoice, "restaurant_table")
        
        if table == None or table == "":
            # Update invoice_printed
            frappe.db.set_value(
                "POS Invoice", invoice, "invoice_printed", 1, update_modified=False
            )
            
            # Validate the update
            new_invoice_printed = frappe.db.get_value("POS Invoice", invoice, "invoice_printed")
            if new_invoice_printed != 1:
                return {"status": "Failure"}                
        else:
            invoice_printed = frappe.db.get_value("POS Invoice", invoice, "invoice_printed")

            if invoice_printed == 0:
                # Update invoice_printed
                frappe.db.set_value(
                    "POS Invoice", invoice, "invoice_printed", 1, update_modified=False
                )

                release_merge_cluster_tables(table)
                # Validate both updates
                new_invoice_printed = frappe.db.get_value("POS Invoice", invoice, "invoice_printed")
                new_table_status = frappe.db.get_value("URY Table", table, "occupied")
                
                if new_invoice_printed != 1 or new_table_status != 0:
                    return {"status": "Failure"}
        
        return {"status": "Success"}
        
    except Exception as e:
        frappe.log_error(message=e, title="Print Fail")
        frappe.throw(_("Error while printing order",e))                   
        return {"status": "Failure"}


@frappe.whitelist()
def print_pos_page(doctype, name, print_format):
    doc_to_check = frappe.get_doc(doctype, name)
    if not frappe.has_permission(doctype, "write", doc=doc_to_check):
        frappe.throw(_("Not permitted to print this document"), frappe.PermissionError)

    data = {"name": name, "doctype": doctype, "print_format": print_format}

    restaurant_table, branch, name = frappe.db.get_value(
        "POS Invoice", name, ["restaurant_table", "branch", "name"]
    )
    print_channel = "{}_{}".format("print", branch)
    frappe.publish_realtime(print_channel, {"data": data})

    invoice_printed = frappe.db.get_value("POS Invoice", name, "invoice_printed")

    if invoice_printed == 0:
        frappe.db.set_value("POS Invoice", name, "invoice_printed", 1)

        if restaurant_table:
            release_merge_cluster_tables(restaurant_table)


@frappe.whitelist()
def qz_certificate():
    site_config = frappe.get_site_config()
    qz_key_value = site_config.get("qz_cert")

    return qz_key_value


# Roles allowed to request QZ Tray signatures. The private key never leaves
# the server; these users may only ask the server to sign a payload.
QZ_SIGNING_ROLES = {
    "Administrator",
    "System Manager",
    "URY Admin",
    "URY Manager",
    "URY Cashier",
    "URY Captain",
}


def _get_qz_private_key():
    """Read the QZ private key server-side.

    `qz_private_key` in site_config may hold the PEM contents directly or a
    path relative to the site's `private` folder.
    """
    key_value = (frappe.get_site_config().get("qz_private_key") or "").strip()

    if not key_value:
        frappe.throw(_("QZ private key is not configured in site config"))

    if key_value.startswith("-----BEGIN"):
        return key_value.encode()

    private_root = os.path.abspath(frappe.get_site_path("private"))
    key_path = os.path.abspath(frappe.get_site_path("private", key_value))

    if os.path.commonpath([key_path, private_root]) != private_root:
        frappe.throw(_("Invalid QZ private key path in site config"))

    with open(key_path, "rb") as key_file:
        return key_file.read()


@frappe.whitelist()
def signature_promise(toSign=None):
    """Server-side QZ Tray signing endpoint (sign-only)."""
    if frappe.session.user == "Guest":
        frappe.throw(_("Not permitted"), frappe.PermissionError)

    if not QZ_SIGNING_ROLES.intersection(frappe.get_roles()):
        frappe.throw(_("Not permitted"), frappe.PermissionError)

    if not toSign:
        frappe.throw(_("Missing payload to sign"))

    private_key = serialization.load_pem_private_key(
        _get_qz_private_key(), password=None
    )

    signature = private_key.sign(
        toSign.encode("utf-8"),
        padding.PKCS1v15(),
        hashes.SHA512(),
    )

    return base64.b64encode(signature).decode("ascii")


def _assert_invoice_print_access(invoice):
	if frappe.session.user == "Guest":
		frappe.throw(_("Not permitted"), frappe.PermissionError)

	doc = frappe.get_doc("POS Invoice", invoice)
	if not frappe.has_permission("POS Invoice", "read", doc=doc):
		frappe.throw(_("Not permitted to print this invoice"), frappe.PermissionError)

	try:
		user_branch = getBranch()
	except frappe.ValidationError:
		if frappe.session.user == "Administrator" or "System Manager" in frappe.get_roles():
			user_branch = None
		else:
			raise

	if user_branch and doc.branch and doc.branch != user_branch:
		frappe.throw(_("Not permitted to print orders outside your active branch"), frappe.PermissionError)
	return doc


def _restaurant_header(doc):
	name = doc.company or "Savor"
	address = ""
	restaurant = None
	if doc.pos_profile:
		restaurant = frappe.db.get_value("POS Profile", doc.pos_profile, "restaurant")
	if restaurant:
		name = restaurant
		address_name = frappe.db.get_value("URY Restaurant", restaurant, "address")
		if address_name:
			address = (
				frappe.db.get_value("Address", address_name, "address_line1")
				or frappe.db.get_value("Address", address_name, "city")
				or ""
			)
	return name, address


def _merged_items(doc):
	merged = []
	index = {}
	for item in doc.items:
		key = (item.item_code, item.rate, item.item_name)
		if key in index:
			row = merged[index[key]]
			row["qty"] += item.qty
			row["amount"] += item.amount
			if item.get("comment"):
				row["comment"] = " ".join(part for part in (row.get("comment"), item.comment) if part)
			continue
		index[key] = len(merged)
		merged.append(
			{
				"item_name": item.item_name,
				"qty": item.qty,
				"rate": item.rate,
				"amount": item.amount,
				"comment": item.get("comment") or item.get("custom_comment") or "",
			}
		)
	return merged


@frappe.whitelist()
def get_thermal_receipt(invoice):
	"""Return receipt fields for the Bluetooth ESC/POS encoder."""
	doc = _assert_invoice_print_access(invoice)
	restaurant_name, restaurant_address = _restaurant_header(doc)
	cashier = doc.get("cashier") or doc.owner
	from ury.ury.api.bill_charges import charge_breakdown
	from ury.ury.api.payment_methods import is_cash_mode, payment_label

	payments = []
	paid_amount = 0
	cash_paid = 0
	for payment in doc.payments or []:
		amount = payment.amount or 0
		paid_amount += amount
		if is_cash_mode(payment.mode_of_payment):
			cash_paid += amount
		payments.append(
			{
				"mode_of_payment": payment.mode_of_payment,
				"label": payment_label(payment.mode_of_payment),
				"amount": amount,
			}
		)
	breakdown = charge_breakdown(doc)
	change_amount = doc.change_amount or 0
	if cash_paid <= 0:
		change_amount = 0
	tax_amount = breakdown["tax_amount"]
	tax_label = breakdown["tax_label"]
	npwp = ""
	if doc.company:
		npwp = frappe.db.get_value("Company", doc.company, "tax_id") or ""
	return {
		"restaurant_name": restaurant_name,
		"restaurant_address": restaurant_address,
		"npwp": npwp,
		"posting_date": str(doc.posting_date or ""),
		"posting_time": str(doc.posting_time or "").split(".")[0],
		"invoice_id": doc.name,
		"customer_name": doc.customer_name or doc.customer or "",
		"cashier_name": frappe.utils.get_fullname(cashier) if cashier else "",
		"table": doc.restaurant_table or "",
		"items": _merged_items(doc),
		"net_total": doc.net_total or 0,
		"discount_amount": doc.discount_amount or 0,
		"service_amount": breakdown["service_amount"],
		"pbjt_amount": breakdown["pbjt_amount"],
		"tax_amount": tax_amount,
		"tax_label": tax_label,
		"grand_total": doc.rounded_total or doc.grand_total or 0,
		"payments": payments,
		"paid_amount": paid_amount or doc.paid_amount or 0,
		"change_amount": change_amount,
	}


@frappe.whitelist()
def get_thermal_kot(invoice):
	"""Return kitchen ticket fields for the Bluetooth ESC/POS encoder."""
	doc = _assert_invoice_print_access(invoice)
	return {
		"table": doc.restaurant_table or "",
		"order_type": doc.order_type or "",
		"posting_date": str(doc.posting_date or ""),
		"posting_time": str(doc.posting_time or "").split(".")[0],
		"invoice_id": doc.name,
		"items": _merged_items(doc),
	}
