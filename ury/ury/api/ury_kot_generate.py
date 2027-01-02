import hashlib
import json

import frappe
from frappe.utils import flt
from ury.ury_pos.api import getBranch

EVENT_MARK_PREFIX = "[savor-event:"


def _kot_comments(comments, event_key):
	base = comments or ""
	if not event_key:
		return base
	mark = f"{EVENT_MARK_PREFIX}{event_key}]"
	return f"{base}\n{mark}".strip()


def invoice_kitchen_revision(invoice_id):
	rows = frappe.get_all(
		"POS Invoice Item",
		filters={"parent": invoice_id},
		fields=["item_code", "qty"],
		order_by="idx",
	)
	raw = "|".join(f"{row.item_code}:{flt(row.qty)}" for row in rows)
	return hashlib.sha1(f"{invoice_id}|{raw}".encode("utf-8")).hexdigest()[:20]


def kitchen_event_key(invoice_id, production, kot_type, items):
	revision = invoice_kitchen_revision(invoice_id)
	payload = ",".join(sorted(f"{item['item_code']}:{flt(item['qty'])}" for item in items))
	return hashlib.sha1(
		f"{invoice_id}|{revision}|{production}|{kot_type}|{payload}".encode("utf-8")
	).hexdigest()


def existing_kitchen_event_kot(invoice_id, production, event_key):
	if not event_key:
		return None
	if frappe.db.table_exists("URY Kitchen Event"):
		done = frappe.db.get_value(
			"URY Kitchen Event",
			{"event_key": event_key, "status": "Done"},
			"kot",
		)
		if done:
			return done
	mark = f"{EVENT_MARK_PREFIX}{event_key}]"
	rows = frappe.get_all(
		"URY KOT",
		filters={"invoice": invoice_id, "production": production, "docstatus": 1},
		fields=["name", "comments", "original_kot"],
	)
	for row in rows:
		blob = f"{row.comments or ''} {row.original_kot or ''}"
		if mark in blob:
			return row.name
	return None


def _claim_kitchen_event(invoice_id, production, kot_type, items, event_key):
	if not event_key or not frappe.db.table_exists("URY Kitchen Event"):
		return True
	existing = frappe.db.get_value(
		"URY Kitchen Event",
		{"event_key": event_key},
		["name", "status", "kot"],
		as_dict=True,
	)
	if existing and existing.status == "Done":
		return False
	stale_before = frappe.utils.add_to_date(frappe.utils.now_datetime(), minutes=-5)
	frappe.db.sql(
		"""
		update `tabURY Kitchen Event`
		set status='Failed'
		where status='Claiming' and ifnull(modified, '2000-01-01') < %s
		""",
		stale_before,
	)
	if not existing:
		doc = frappe.get_doc(
			{
				"doctype": "URY Kitchen Event",
				"invoice": invoice_id,
				"production": production,
				"event_type": kot_type,
				"event_key": event_key,
				"payload": json.dumps(
					[{"item_code": item["item_code"], "qty": item["qty"]} for item in items],
					sort_keys=True,
				),
				"status": "Pending",
			}
		)
		doc.insert(ignore_permissions=True)
		existing = frappe._dict(name=doc.name, status="Pending")
	owner = frappe.generate_hash(length=10)
	frappe.db.sql(
		"""
		update `tabURY Kitchen Event`
		set status='Claiming', claim_owner=%s
		where name=%s and status in ('Pending', 'Failed')
		""",
		(owner, existing.name),
	)
	count = frappe.db.sql("select row_count()")[0][0]
	return int(count or 0) == 1


def _mark_kitchen_event_done(invoice_id, production, event_key, kot_name):
	if not event_key or not frappe.db.table_exists("URY Kitchen Event"):
		return
	frappe.db.sql(
		"""
		update `tabURY Kitchen Event`
		set status='Done', kot=%s
		where event_key=%s
		""",
		(kot_name, event_key),
	)


def _mark_kitchen_event_failed(event_key):
	if not event_key or not frappe.db.table_exists("URY Kitchen Event"):
		return
	frappe.db.sql(
		"""
		update `tabURY Kitchen Event`
		set status='Failed'
		where event_key=%s and status='Claiming'
		""",
		event_key,
	)


# Load JSON data or return as is if it's already a Python dictionary
def load_json(data):
    if isinstance(data, str):
        return json.loads(data)
    return data


# Create a list of order items from a list of input items
def create_order_items(items):
    order_items = []
    for item in items:
        order_item = {
            "item_code": item.get("item", item.get("item_code")),
            "qty": item["qty"],
            "item_name": item["item_name"],
            "comments": item.get("comment", item.get("comments", "")),
        }
        order_items.append(order_item)
    return order_items


# Create a KOT (Kitchen Order Ticket) document
def create_kot_doc(
    invoice_id,
    customer,
    restaurant_table,
    items,
    kot_type,
    comments,
    pos_profile_id,
    kot_naming_series,
    production,
    event_key=None,
):
    pos_invoice = frappe.get_doc("POS Invoice", invoice_id)
    order_number = pos_invoice.custom_ury_order_number
    is_aggregator = 0
    if pos_invoice.order_type == "Aggregators":
        is_aggregator = 1
    kot_doc = frappe.get_doc(
        {
            "doctype": "URY KOT",
            "invoice": invoice_id,
            "restaurant_table": restaurant_table,
            "custom_merged_tables": pos_invoice.get("custom_merged_tables"),
            "customer_name": customer,
            "pos_profile": pos_profile_id,
            "comments": _kot_comments(comments, event_key),
            "type": kot_type,
            "naming_series": kot_naming_series,
            "production": production,
            "aggregator_id":pos_invoice.custom_aggregator_id,
            "is_aggregator":is_aggregator,
            "order_no":order_number
        }
    )
    branch = pos_invoice.branch or frappe.db.get_value("POS Profile", pos_profile_id, "branch")
    if not branch:
        frappe.throw("Invoice branch is required to create a kitchen ticket.")
    if restaurant_table:
        room = frappe.db.get_value("URY Table", restaurant_table, "restaurant_room")
        restaurant = frappe.db.get_value("URY Table", restaurant_table, "restaurant")
        menu = frappe.db.get_value("Menu for Room", {"room": room,"parent":restaurant}, "menu")
        
    else:
        menu = frappe.db.get_value("URY Restaurant", {"branch": branch}, "active_menu")

    for item in items:
        course = frappe.db.get_value("URY Menu Item", {"item": item["item_code"],"parent":menu}, "course")
        kot_doc.append(
            "kot_items",
            {
                "item": item["item_code"],
                "item_name": item["item_name"],
                "quantity": item["qty"],
                "comments": item["comments"],
                "course":course,
                "kitchen_status": "Received",
            },
        )
    kot_doc.insert()
    kot_doc.submit()
    _mark_kitchen_event_done(invoice_id, production, event_key, kot_doc.name)
    return kot_doc.name

# Function to get all production item groups for a given branch
def get_all_production_item_groups(branch):
    productions = frappe.db.get_all(
        "URY Production Unit", filters={"branch": branch}, fields=["name"]
    )
    if productions:
        all_production_item_groups = set()
        for production in productions:
            productionItemGroupslist = frappe.get_all(
                "URY Production Item Groups",
                fields=["item_group"],
                filters={
                    "parent": production.name,
                    "parenttype": "URY Production Unit",
                },
                order_by="idx",
            )
            productionItemGroups = [
                item_group.item_group for item_group in productionItemGroupslist
            ]
            all_production_item_groups.update(productionItemGroups)
        return all_production_item_groups


# Process items to create KOT documents
def process_items_for_kot(
    invoice_id,
    customer,
    restaurant_table,
    items,
    comments,
    pos_profile_id,
    kot_naming_series,
    kot_type,
):
    kot_items = create_order_items(items)
    pos_profile = frappe.get_doc("POS Profile", pos_profile_id)
    productions = frappe.db.get_all(
        "URY Production Unit", filters={"branch": pos_profile.branch}, fields=["name"]
    )

    created_kot_names = []

    if productions:
        all_production_item_groups = get_all_production_item_groups(pos_profile.branch)
        
        # Iterate through each item and check if item group belongs to a production unit
        for item in kot_items:
            item_group = frappe.db.get_value("Item", item["item_code"], "item_group")
            item_code = item["item_code"]
            if item_group not in all_production_item_groups:
                frappe.msgprint(
                    f"Item group '{item_group}' for item '{item_code}' is not in any production."
                )
        for production in productions:
            productionItemGroupslist = frappe.get_all(
                "URY Production Item Groups",
                fields=["item_group"],
                filters={
                    "parent": production.name,
                    "parenttype": "URY Production Unit",
                },
                order_by="idx",
            )
            productionItemGroups = [
                item_group.item_group for item_group in productionItemGroupslist
            ]
            production_items = [
                item
                for item in kot_items
                if frappe.db.get_value("Item", item["item_code"], "item_group")
                in productionItemGroups
            ]

            if production_items:
                invoice_exist = frappe.db.exists(
                    "URY KOT",
                    {
                        "invoice": invoice_id,
                        "docstatus": 1,
                        "production": production.name,
                    },
                )
                if invoice_exist:
                    kot_type = "Order Modified"

                event_key = kitchen_event_key(invoice_id, production.name, kot_type, production_items)
                existing_event = existing_kitchen_event_kot(invoice_id, production.name, event_key)
                if existing_event:
                    created_kot_names.append(existing_event)
                    continue
                if not _claim_kitchen_event(
                    invoice_id, production.name, kot_type, production_items, event_key
                ):
                    existing_event = existing_kitchen_event_kot(invoice_id, production.name, event_key)
                    if existing_event:
                        created_kot_names.append(existing_event)
                    continue

                try:
                    kot_name = create_kot_doc(
                        invoice_id,
                        customer,
                        restaurant_table,
                        production_items,
                        kot_type,
                        comments,
                        pos_profile_id,
                        kot_naming_series,
                        production.name,
                        event_key=event_key,
                    )
                except Exception:
                    _mark_kitchen_event_failed(event_key)
                    raise
                created_kot_names.append(kot_name)
    else:
        frappe.throw(
            "Create URY Production unit against POS Profile: %s " % pos_profile.name
        )

    return created_kot_names


# Process items to create a cancel KOT document
def process_items_for_cancel_kot(
    invoice_id,
    customer,
    restaurant_table,
    items,
    comments,
    pos_profile_id,
    cancel_kot_naming_series,
    kot_type,
    invoiceItems,
):

    kot_items = create_order_items(items)
    pos_profile = frappe.get_doc("POS Profile", pos_profile_id)
    productions = frappe.db.get_all(
        "URY Production Unit", filters={"branch": pos_profile.branch}, fields=["name"]
    )

    created_kot_names = []

    for production in productions:
        productionDoc = frappe.get_doc("URY Production Unit", production.name)
        productionItemGroups = [
            item_group.item_group for item_group in productionDoc.item_groups
        ]
        production_items = [
            item
            for item in kot_items
            if frappe.get_doc("Item", item["item_code"]).item_group
            in productionItemGroups
        ]

        if production_items:
            event_key = kitchen_event_key(invoice_id, production.name, kot_type, production_items)
            existing_event = existing_kitchen_event_kot(invoice_id, production.name, event_key)
            if existing_event:
                created_kot_names.append(existing_event)
                continue
            if not _claim_kitchen_event(
                invoice_id, production.name, kot_type, production_items, event_key
            ):
                existing_event = existing_kitchen_event_kot(invoice_id, production.name, event_key)
                if existing_event:
                    created_kot_names.append(existing_event)
                continue
            try:
                kot_name = create_cancel_kot_doc(
                    invoice_id,
                    restaurant_table,
                    production_items,
                    kot_type,
                    customer,
                    comments,
                    pos_profile_id,
                    cancel_kot_naming_series,
                    invoiceItems,
                    production.name,
                    event_key=event_key,
                )
            except Exception:
                _mark_kitchen_event_failed(event_key)
                raise
            created_kot_names.append(kot_name)

    return created_kot_names


# Create a cancel KOT document
def create_cancel_kot_doc(
    invoice_id,
    restaurant_table,
    cancel_items,
    kot_type,
    customer,
    comments,
    pos_profile_id,
    cancel_kot_naming_series,
    invoiceItems,
    production,
    event_key=None,
):
    pos_invoice = frappe.get_doc("POS Invoice", invoice_id)
    order_number = pos_invoice.custom_ury_order_number  
    is_aggregator = 0
    if pos_invoice.order_type == "Aggregators":
        is_aggregator = 1
    kot_list = frappe.db.get_list(
        "URY KOT",
        filters={
            "invoice": invoice_id,
            "type": ("in", ("New Order", "Order Modified")),
        },
        fields=("name"),
    )

    # Find original KOTs related to the cancel items
    original_kots = []
    for cancelItem in cancel_items:
        for kot in kot_list:
            kot_doc = frappe.get_doc("URY KOT", kot.name)
            kot_cancel_items = kot_doc.kot_items
            itemCheckFlag = False
            for kotItem in kot_cancel_items:
                if cancelItem["item_code"] == kotItem.item:
                    itemCheckFlag = True
            if itemCheckFlag:
                original_kots.append(kot_doc.name)
                break

    # Remove duplicate KOT names and join them into a single string
    set_kots = [*set(original_kots)]
    set_kots = ",".join(set_kots)
    kot_cancel_doc = frappe.get_doc(
        {
            "doctype": "URY KOT",
            "naming_series": cancel_kot_naming_series,
            "original_kot": set_kots,
            "restaurant_table": restaurant_table,
            "customer_name": customer,
            "type": kot_type,
            "invoice": invoice_id,
            "pos_profile": pos_profile_id,
            "comments": _kot_comments(comments, event_key),
            "production": production,
            "is_aggregator":is_aggregator,
            "order_no":order_number
        }
    )

    branch = pos_invoice.branch or frappe.db.get_value("POS Profile", pos_profile_id, "branch")
    if not branch:
        frappe.throw("Invoice branch is required to create a kitchen ticket.")
    if restaurant_table:
        room = frappe.db.get_value("URY Table", restaurant_table, "restaurant_room")
        restaurant = frappe.db.get_value("URY Table", restaurant_table, "restaurant")
        menu = frappe.db.get_value("Menu for Room", {"room": room,"parent":restaurant}, "menu")
        
    else:
        menu = frappe.db.get_value("URY Restaurant", {"branch": branch}, "active_menu")
    for cancelItem in cancel_items:
        course = frappe.db.get_value("URY Menu Item", {"item": cancelItem["item_code"],"parent":menu}, "course")
        for item in invoiceItems:
            if cancelItem["item_code"] == item["item_code"]:
                kot_cancel_doc.append(
                    "kot_items",
                    {
                        "item": cancelItem["item_code"],
                        "item_name": cancelItem["item_name"],
                        "cancelled_qty": abs(int(cancelItem["qty"])),
                        "quantity": item["qty"],
                        "comments": cancelItem["comments"],
                        "course":course,
                        "kitchen_status": "Cancelled",
                    },
                )

    kot_cancel_doc.insert()
    kot_cancel_doc.submit()
    _mark_kitchen_event_done(invoice_id, production, event_key, kot_cancel_doc.name)
    return kot_cancel_doc.name


# Whitelisted function to handle KOT entry
@frappe.whitelist()
def kot_execute(
    invoice_id,
    customer,
    restaurant_table=None,
    current_items=[],
    previous_items=[],
    comments=None,
):
    from frappe import _

    pos_invoice = frappe.get_doc("POS Invoice", invoice_id)
    if not frappe.has_permission("POS Invoice", "write", doc=pos_invoice):
        frappe.throw(_("Not permitted to execute KOT for this invoice"), frappe.PermissionError)

    current_items = load_json(current_items)
    previous_items = load_json(previous_items)
    new_invoice_items_array = create_order_items(previous_items)
    new_Order_items_array = create_order_items(current_items)

    final_array = compare_two_array(new_Order_items_array, new_invoice_items_array)
    removed_item = get_removed_items(new_invoice_items_array, new_Order_items_array)

    pos_profile_id = pos_invoice.pos_profile
    pos_profile = frappe.get_doc("POS Profile", pos_profile_id)
    kot_naming_series = pos_profile.custom_kot_naming_series
    if kot_naming_series:
        cancel_kot_naming_series = "CNCL-" + kot_naming_series
    else:
        frappe.throw(
            "KOT Naming Series is mandatory for the auto creation of KOT.Ensure it is configured in the POS Profile: %s"
            % pos_profile.name
        )

    from ury.ury.api.ury_waiter_print import print_combined_waiter_order_slip

    positive_qty_items = [item for item in final_array if int(item["qty"]) > 0]
    negative_qty_items = [item for item in final_array if int(item["qty"]) <= 0]
    total_cancel_items = negative_qty_items + removed_item
    created_kot_names = []

    if positive_qty_items:
        existing_kot = frappe.db.exists("URY KOT", {"invoice": invoice_id, "docstatus": 1})
        created_kot_names.extend(
            process_items_for_kot(
                invoice_id,
                customer,
                restaurant_table,
                positive_qty_items,
                comments,
                pos_profile_id,
                kot_naming_series,
                "Order Modified" if existing_kot else "New Order",
            )
        )
    if total_cancel_items:
        created_kot_names.extend(
            process_items_for_cancel_kot(
                invoice_id,
                customer,
                restaurant_table,
                total_cancel_items,
                comments,
                pos_profile_id,
                cancel_kot_naming_series,
                "Partially cancelled",
                new_invoice_items_array,
            )
        )

    if created_kot_names:
        print_combined_waiter_order_slip(invoice_id, created_kot_names, restaurant_table)


# Compare two arrays and return the items that are different
def compare_two_array(array_1, array_2):
    finalarray = []
    for index, x in enumerate(array_1):
        a = list(
            filter(
                lambda y: y["item_code"] == x["item_code"] and y["qty"] == x["qty"],
                array_2,
            )
        )
        if len(a) == 0:
            b = list(filter(lambda z: z["item_code"] == x["item_code"], array_2))
            for qtb in b:
                x["qty"] = int(x["qty"]) - int(qtb["qty"])
            finalarray.append(x)
    return finalarray


# Get the items that have been removed from the second array compared to the first array
def get_removed_items(array_1, array_2):
    removed_objects = [
        obj
        for obj in array_1
        if obj["item_code"] not in [x["item_code"] for x in array_2]
    ]
    return removed_objects
