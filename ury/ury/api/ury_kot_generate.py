import hashlib
import json

import frappe
from frappe.utils import flt
from ury.ury_pos.api import getBranch

EVENT_MARK_PREFIX = "[savor-event:"


def _kot_comments(comments, event_key, revision=None, signature=None):
	base = comments or ""
	parts = [base] if base else []
	if event_key:
		parts.append(f"{EVENT_MARK_PREFIX}{event_key}]")
	if revision and signature:
		parts.append(f"[savor-rev:{revision}:{signature}]")
	return "\n".join(parts).strip()


def invoice_item_signature(invoice_id):
	rows = frappe.get_all(
		"POS Invoice Item",
		filters={"parent": invoice_id},
		fields=["item_code", "qty"],
		order_by="item_code",
	)
	qty_by_item = {}
	for row in rows:
		qty_by_item[row.item_code] = qty_by_item.get(row.item_code, 0) + flt(row.qty)
	raw = "|".join(f"{code}:{qty_by_item[code]}" for code in sorted(qty_by_item))
	return hashlib.sha1(f"{invoice_id}|{raw}".encode("utf-8")).hexdigest()[:20]


def invoice_kitchen_revision(invoice_id):
	return resolve_kitchen_revision(invoice_id)


def _payload_signature(payload):
	if not payload:
		return None
	try:
		data = json.loads(payload)
	except (TypeError, ValueError):
		return None
	if isinstance(data, dict):
		return data.get("signature")
	return None


def _revision_from_kot_comments(invoice_id, signature):
	latest = 0
	latest_signature = None
	rows = frappe.get_all(
		"URY KOT",
		filters={"invoice": invoice_id, "docstatus": 1},
		fields=["comments", "creation"],
		order_by="creation asc",
	)
	for row in rows:
		blob = row.comments or ""
		marker = "[savor-rev:"
		if marker not in blob:
			continue
		try:
			token = blob.split(marker, 1)[1].split("]", 1)[0]
			rev_text, stored_signature = token.split(":", 1)
			rev = int(rev_text)
		except (TypeError, ValueError, IndexError):
			continue
		if rev >= latest:
			latest = rev
			latest_signature = stored_signature
	if latest and latest_signature == signature:
		return str(latest)
	if latest:
		return str(latest + 1)
	return "1"


def resolve_kitchen_revision(invoice_id):
	signature = invoice_item_signature(invoice_id)
	if not frappe.db.table_exists("URY Kitchen Event"):
		return _revision_from_kot_comments(invoice_id, signature)
	fields = ["payload", "status"]
	if frappe.db.has_column("URY Kitchen Event", "revision"):
		fields.append("revision")
	rows = frappe.get_all(
		"URY Kitchen Event",
		filters={"invoice": invoice_id},
		fields=fields,
		order_by="creation asc",
	)
	latest = 0
	latest_signature = None
	has_revision = frappe.db.has_column("URY Kitchen Event", "revision")
	sequence = 0
	for row in rows:
		payload_signature = _payload_signature(row.payload)
		if has_revision:
			try:
				rev = int(row.get("revision") or 0)
			except (TypeError, ValueError):
				rev = 0
			if rev >= latest:
				latest = rev
				latest_signature = payload_signature or latest_signature
		elif payload_signature and payload_signature != latest_signature:
			sequence += 1
			latest = sequence
			latest_signature = payload_signature
	if latest and latest_signature == signature:
		return str(latest)
	if latest:
		return str(latest + 1)
	return "1"


def kitchen_event_key(invoice_id, production, kot_type, items, revision=None):
	revision = revision or resolve_kitchen_revision(invoice_id)
	return hashlib.sha1(
		f"{invoice_id}|{revision}|{production}|{kot_type}".encode("utf-8")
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


def stored_event_type(invoice_id, production, revision, default_type):
	if not frappe.db.table_exists("URY Kitchen Event"):
		return default_type
	filters = {"invoice": invoice_id, "production": production}
	if frappe.db.has_column("URY Kitchen Event", "revision"):
		filters["revision"] = str(revision)
	rows = frappe.get_all("URY Kitchen Event", filters=filters, pluck="event_type")
	if default_type in {"Partially cancelled", "Cancelled"}:
		for event_type in rows:
			if event_type in {"Partially cancelled", "Cancelled"}:
				return event_type
		return default_type
	for event_type in rows:
		if event_type in {"New Order", "Order Modified"}:
			return event_type
	return default_type


def _claim_kitchen_event(invoice_id, production, kot_type, items, event_key, revision=None):
	if not event_key or not frappe.db.table_exists("URY Kitchen Event"):
		return True
	existing = frappe.db.get_value(
		"URY Kitchen Event",
		{"event_key": event_key},
		["name", "status", "kot", "claim_owner"],
		as_dict=True,
	)
	if existing and existing.status == "Done":
		return False
	stale_before = frappe.utils.add_to_date(frappe.utils.now_datetime(), minutes=-5)
	frappe.db.sql(
		"""
		update `tabURY Kitchen Event`
		set status='Failed', modified=%s
		where status='Claiming' and ifnull(modified, '2000-01-01') < %s
		""",
		(frappe.utils.now_datetime(), stale_before),
	)
	if not existing:
		payload = {
			"signature": invoice_item_signature(invoice_id),
			"items": [{"item_code": item["item_code"], "qty": item["qty"]} for item in items],
		}
		doc_data = {
			"doctype": "URY Kitchen Event",
			"invoice": invoice_id,
			"production": production,
			"event_type": kot_type,
			"event_key": event_key,
			"payload": json.dumps(payload, sort_keys=True),
			"status": "Pending",
		}
		if frappe.db.has_column("URY Kitchen Event", "revision"):
			doc_data["revision"] = str(revision or resolve_kitchen_revision(invoice_id))
		doc = frappe.get_doc(doc_data)
		doc.insert(ignore_permissions=True)
		existing = frappe._dict(name=doc.name, status="Pending")
	owner = frappe.generate_hash(length=10)
	frappe.db.sql(
		"""
		update `tabURY Kitchen Event`
		set status='Claiming', claim_owner=%s, modified=%s
		where name=%s and status in ('Pending', 'Failed')
		""",
		(owner, frappe.utils.now_datetime(), existing.name),
	)
	claimed = frappe.db.get_value(
		"URY Kitchen Event",
		existing.name,
		["status", "claim_owner"],
		as_dict=True,
	)
	return bool(claimed and claimed.status == "Claiming" and claimed.claim_owner == owner)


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
    revision=None,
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
            "comments": _kot_comments(comments, event_key, revision or resolve_kitchen_revision(invoice_id), invoice_item_signature(invoice_id)),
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
    revision=None,
):
    kot_items = create_order_items(items)
    pos_profile = frappe.get_doc("POS Profile", pos_profile_id)
    productions = frappe.db.get_all(
        "URY Production Unit", filters={"branch": pos_profile.branch}, fields=["name"]
    )
    revision = revision or resolve_kitchen_revision(invoice_id)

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
                production_type = "Order Modified" if invoice_exist else "New Order"
                production_type = stored_event_type(
                    invoice_id, production.name, revision, production_type
                )

                event_key = kitchen_event_key(
                    invoice_id, production.name, production_type, production_items, revision=revision
                )
                existing_event = existing_kitchen_event_kot(invoice_id, production.name, event_key)
                if existing_event:
                    created_kot_names.append(existing_event)
                    continue
                if not _claim_kitchen_event(
                    invoice_id, production.name, production_type, production_items, event_key, revision=revision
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
                        production_type,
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
    revision=None,
):

    kot_items = create_order_items(items)
    pos_profile = frappe.get_doc("POS Profile", pos_profile_id)
    productions = frappe.db.get_all(
        "URY Production Unit", filters={"branch": pos_profile.branch}, fields=["name"]
    )
    revision = revision or resolve_kitchen_revision(invoice_id)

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
            production_type = stored_event_type(invoice_id, production.name, revision, kot_type)
            event_key = kitchen_event_key(
                invoice_id, production.name, production_type, production_items, revision=revision
            )
            existing_event = existing_kitchen_event_kot(invoice_id, production.name, event_key)
            if existing_event:
                created_kot_names.append(existing_event)
                continue
            if not _claim_kitchen_event(
                invoice_id, production.name, production_type, production_items, event_key, revision=revision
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
    revision=None,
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
            "comments": _kot_comments(comments, event_key, revision or resolve_kitchen_revision(invoice_id), invoice_item_signature(invoice_id)),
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

    from ury.ury.api.bill_mode import invoice_requires_payment_before_kitchen

    if invoice_requires_payment_before_kitchen(pos_invoice) and int(pos_invoice.docstatus or 0) != 1:
        frappe.throw(_("Tagihan Pay Now belum lunas. Tiket dapur ditahan sampai pembayaran."))

    current_items = _canonical_invoice_items(pos_invoice, current_items)
    revision = resolve_kitchen_revision(invoice_id)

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

    created_kot_names = []
    productions = frappe.db.get_all(
        "URY Production Unit",
        filters={"branch": pos_profile.branch},
        fields=["name"],
    )
    covered = _kot_net_by_production(invoice_id)
    current_by_item = {
        item["item_code"]: item for item in create_order_items(current_items)
    }

    for production in productions:
        groups = {
            row.item_group
            for row in frappe.get_all(
                "URY Production Item Groups",
                fields=["item_group"],
                filters={"parent": production.name, "parenttype": "URY Production Unit"},
            )
        }
        needed = {}
        needed_rows = []
        for code, item in current_by_item.items():
            if frappe.db.get_value("Item", code, "item_group") in groups:
                needed[code] = flt(item["qty"])
                needed_rows.append(item)
        sent = covered.get(production.name, {})
        add_items = []
        cancel_items = []
        for code, qty in needed.items():
            delta = qty - flt(sent.get(code))
            row = dict(current_by_item[code])
            if delta > 0:
                row["qty"] = delta
                add_items.append(row)
            elif delta < 0:
                row["qty"] = abs(delta)
                cancel_items.append(row)
        for code, qty in sent.items():
            if code not in needed and flt(qty) > 0:
                cancel_items.append(
                    {
                        "item_code": code,
                        "item_name": code,
                        "qty": abs(flt(qty)),
                        "comments": "",
                    }
                )
        previous_rows = [
            {"item_code": code, "item_name": code, "qty": qty, "comments": ""}
            for code, qty in sent.items()
            if flt(qty) > 0
        ]
        if add_items:
            production_type = stored_event_type(
                invoice_id,
                production.name,
                revision,
                "Order Modified" if sent else "New Order",
            )
            event_key = kitchen_event_key(
                invoice_id, production.name, production_type, add_items, revision=revision
            )
            existing_event = existing_kitchen_event_kot(invoice_id, production.name, event_key)
            if existing_event:
                created_kot_names.append(existing_event)
            elif _claim_kitchen_event(
                invoice_id, production.name, production_type, add_items, event_key, revision=revision
            ):
                try:
                    created_kot_names.append(
                        create_kot_doc(
                            invoice_id,
                            customer,
                            restaurant_table,
                            add_items,
                            production_type,
                            comments,
                            pos_profile_id,
                            kot_naming_series,
                            production.name,
                            event_key=event_key,
                            revision=revision,
                        )
                    )
                except Exception:
                    _mark_kitchen_event_failed(event_key)
                    raise
        if cancel_items:
            production_type = stored_event_type(
                invoice_id, production.name, revision, "Partially cancelled"
            )
            event_key = kitchen_event_key(
                invoice_id, production.name, production_type, cancel_items, revision=revision
            )
            existing_event = existing_kitchen_event_kot(invoice_id, production.name, event_key)
            if existing_event:
                created_kot_names.append(existing_event)
            elif _claim_kitchen_event(
                invoice_id, production.name, production_type, cancel_items, event_key, revision=revision
            ):
                try:
                    created_kot_names.append(
                        create_cancel_kot_doc(
                            invoice_id,
                            restaurant_table,
                            cancel_items,
                            production_type,
                            customer,
                            comments,
                            pos_profile_id,
                            cancel_kot_naming_series,
                            previous_rows or needed_rows,
                            production.name,
                            event_key=event_key,
                            revision=revision,
                        )
                    )
                except Exception:
                    _mark_kitchen_event_failed(event_key)
                    raise

    if created_kot_names:
        print_combined_waiter_order_slip(invoice_id, created_kot_names, restaurant_table)


def _canonical_invoice_items(pos_invoice, caller_items):
	rows = list(getattr(pos_invoice, "items", None) or [])
	if rows:
		qty_by_item = {}
		name_by_item = {}
		comment_by_item = {}
		for row in rows:
			code = row.item_code
			qty_by_item[code] = qty_by_item.get(code, 0) + flt(row.qty)
			name_by_item[code] = row.item_name or code
			comment_by_item[code] = getattr(row, "comment", None) or getattr(row, "comments", None) or ""
		return [
			{
				"item": code,
				"item_code": code,
				"item_name": name_by_item[code],
				"qty": qty_by_item[code],
				"comments": comment_by_item[code],
			}
			for code in qty_by_item
		]
	return load_json(caller_items) or []


def _kot_net_by_production(invoice_name):
	covered = {}
	kots = frappe.get_all(
		"URY KOT",
		filters={"invoice": invoice_name, "docstatus": 1},
		fields=["name", "production", "type"],
	)
	for kot in kots:
		rows = frappe.get_all(
			"URY KOT Items",
			filters={"parent": kot.name},
			fields=["item", "quantity", "cancelled_qty"],
		)
		bucket = covered.setdefault(kot.production, {})
		for row in rows:
			if kot.type in {"Cancelled", "Partially cancelled"}:
				qty = -abs(flt(row.cancelled_qty or row.quantity))
			else:
				qty = flt(row.quantity)
			bucket[row.item] = bucket.get(row.item, 0) + qty
	return covered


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
