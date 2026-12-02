#!/usr/bin/env python3
"""
Export SADC-specific customizations from a live Frappe/ERPNext site into this app's
fixtures folder.

READ ONLY. This script only performs GET requests. It never writes to the site.

Usage (PowerShell):
    $env:SADC_SITE="https://sadc.metadaftr.com"
    $env:SADC_API_KEY="<key>"
    $env:SADC_API_SECRET="<secret>"
    python scripts/export_from_site.py

What is exported:
    fixtures/custom_field.json            SADC owned custom fields (allow-list below)
    fixtures/property_setter.json         field/layout/print/label customisations
    fixtures/workflow.json                approval workflows
    fixtures/workflow_state.json          workflow state master
    fixtures/workflow_action_master.json  workflow action master
    fixtures/notification.json            notifications
    fixtures/print_format.json            SADC print formats
    fixtures/client_script.json           client scripts
    fixtures/role.json                    SADC role(s)
    data/proforma_invoice_creator_permissions.json   role permissions (applied by patch)

Anything owned by ksa_compliance / hrms is intentionally NOT bundled, those apps
re-create their own fields on migrate and bundling them here would cause conflicts
on app upgrades.
"""

from __future__ import annotations

import json
import os
import pathlib
import sys
import urllib.error
import urllib.parse
import urllib.request

APP_ROOT = pathlib.Path(__file__).resolve().parent.parent
APP_PKG = APP_ROOT / "sadc_custom"
FIXTURES = APP_PKG / "fixtures"
DATA = APP_PKG / "data"

MODULE = "SADC Custom"

SITE = os.environ.get("SADC_SITE", "").rstrip("/")
API_KEY = os.environ.get("SADC_API_KEY", "")
API_SECRET = os.environ.get("SADC_API_SECRET", "")

if not (SITE and API_KEY and API_SECRET):
    sys.exit("Set SADC_SITE, SADC_API_KEY and SADC_API_SECRET environment variables.")

HEADERS = {
    "Authorization": f"token {API_KEY}:{API_SECRET}",
    "Accept": "application/json",
}

DROP_KEYS = {
    "creation", "modified", "modified_by", "owner", "docstatus",
    "_user_tags", "_comments", "_assign", "_liked_by",
    "lft", "rgt", "old_parent", "parent", "parenttype", "parentfield",
}

# DocTypes whose custom fields belong to SADC (not to ksa_compliance / hrms).
SADC_CUSTOM_FIELDS = {
    "Sales Invoice": [
        "sadc_ref_no", "bank_term", "bank_details", "custom_return_reason",
        "custom_section_break_becvo", "workflow_state",
    ],
    "Sales Order": ["sadc_ref_no", "skip_delivery_note", "workflow_state"],
    "Delivery Note": ["custom_dimensions_section"],
    "Contact": ["is_billing_contact"],
    "Print Settings": [
        "compact_item_print", "print_taxes_with_zero_amount", "print_uom_after_quantity",
    ],
}

# Property setters are site level customisations. These two doctypes are excluded:
#  - Unicommerce Shipment Manifest: leftover of an app that is no longer installed
#  - Sales Invoice Additional Fields: owned by ksa_compliance
PS_EXCLUDE_DOCTYPES = {"Unicommerce Shipment Manifest", "Sales Invoice Additional Fields"}

SADC_PRINT_FORMATS = [
    "SADC Sales Invoice",
    "SADC Sales Invoice (OLD QR)",
    "SADC Proforma Invoice",
    "sadc sale invoice print",
]

SADC_CLIENT_SCRIPTS = ["Custom Zatca Status"]
SADC_ROLES = ["Proforma Invoice Creator"]
SADC_WORKFLOWS = ["Proforma Invoice New WorkFlow", "Sales Invoice Workflow", "Proforma Workflow"]


def call(method: str, **params) -> dict:
    url = f"{SITE}/api/method/{method}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=60) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    return payload.get("message", payload)


def get_all(doctype: str, filters: list | None = None, order_by: str = "name asc",
            fields: list | None = None) -> list[dict]:
    # Only ask for real columns. Fetching full docs happens per record below.
    fields = fields or ["name"]
    params = {
        "doctype": doctype,
        "fields": json.dumps(fields),
        "limit_page_length": 1000,
        "order_by": order_by,
    }
    if filters:
        params["filters"] = json.dumps(filters)
    rows = call("frappe.client.get_list", **params)
    return rows


def get_doc(doctype: str, name: str) -> dict:
    return call("frappe.client.get", doctype=doctype, name=name)


def clean(value):
    if isinstance(value, dict):
        return {
            k: clean(v)
            for k, v in value.items()
            if k not in DROP_KEYS and v not in ("", None, [], {})
        }
    if isinstance(value, list):
        return [clean(v) for v in value]
    return value


CHILD_DROP_KEYS = DROP_KEYS | {"name", "doctype", "docstatus", "modified", "idx"}


def clean_doc(doc: dict, doctype: str) -> dict:
    out = clean(doc)
    out["doctype"] = doctype
    if "module" in doc:
        out["module"] = MODULE
    # child tables must not carry names / parent pointers (same as Frappe's own
    # fixtures exporter), otherwise re-importing a fixture collides with the
    # hash names already stored in the database.
    for _, value in list(out.items()):
        if isinstance(value, list):
            out[_] = [
                {k: v for k, v in row.items() if k not in CHILD_DROP_KEYS}
                for row in value
                if isinstance(row, dict)
            ]
    return out


DOCFIELD_TO_CUSTOM_FIELD = {
    "label": "label",
    "fieldtype": "fieldtype",
    "options": "options",
    "insert_after": "insert_after",
    "read_only": "read_only",
    "hidden": "hidden",
    "print_hide": "print_hide",
    "in_list_view": "in_list_view",
    "reqd": "reqd",
    "default": "default",
    "depends_on": "depends_on",
    "mandatory_depends_on": "mandatory_depends_on",
    "description": "description",
    "unique": "unique",
    "no_copy": "no_copy",
    "allow_on_submit": "allow_on_submit",
    "collapsible": "collapsible",
    "length": "length",
    "precision": "precision",
    "fetch_from": "fetch_from",
    "fetch_if_empty": "fetch_if_empty",
    "translatable": "translatable",
}


def synth_custom_field(dt: str, fieldname: str, docfield: dict) -> dict:
    """Build a Custom Field record for a field that currently lives directly in a
    core DocType JSON. This is what lets the app ship the field without patching
    ERPNext core files."""
    cf = {
        "doctype": "Custom Field",
        "name": f"{dt}-{fieldname}",
        "module": MODULE,
        "dt": dt,
        "fieldname": fieldname,
        "label": docfield.get("label") or (
            "" if docfield.get("fieldtype") in ("Section Break", "Column Break", "Tab Break")
            else fieldname.replace("_", " ").title()
        ),
    }
    for src, dst in DOCFIELD_TO_CUSTOM_FIELD.items():
        if src == "label":
            continue
        value = docfield.get(src)
        if value not in (None, "", 0, []):
            cf[dst] = value
    return clean(cf)


def write_json(name: str, rows: list[dict]) -> None:
    FIXTURES.mkdir(parents=True, exist_ok=True)
    path = FIXTURES / name
    text = json.dumps(rows, indent=1, sort_keys=True, ensure_ascii=False) + "\n"
    path.write_text(text, encoding="utf-8")
    print(f"  {path.relative_to(APP_ROOT)}  ({len(rows)} records, {len(text)/1024:.1f} KB)")


def main() -> None:
    print(f"Reading from {SITE} (read only) ...")

    # --- custom fields -----------------------------------------------------
    cf_rows = []
    for dt, fieldnames in SADC_CUSTOM_FIELDS.items():
        meta = call("frappe.client.get", doctype="DocType", name=dt)
        docfields = {f.get("fieldname"): f for f in meta.get("fields", [])}
        field_order = [f.get("fieldname") for f in meta.get("fields", [])]
        for fn in fieldnames:
            name = f"{dt}-{fn}"
            try:
                cf_rows.append(clean_doc(get_doc("Custom Field", name), "Custom Field"))
            except urllib.error.HTTPError as exc:
                if exc.code != 404:
                    raise
                docfield = docfields.get(fn)
                if not docfield:
                    print(f"  WARN {name}: neither Custom Field nor DocField found, skipped")
                    continue
                print(f"  note: {name} lives in core DocType -> exported as Custom Field")
                record = synth_custom_field(dt, fn, docfield)
                if not record.get("insert_after") and fn in field_order:
                    index = field_order.index(fn)
                    previous = next(
                        (field_order[i] for i in range(index - 1, -1, -1) if field_order[i]),
                        None,
                    )
                    if previous:
                        record["insert_after"] = previous
                cf_rows.append(record)
    print("custom fields")
    write_json("custom_field.json", cf_rows)

    # --- property setters --------------------------------------------------
    ps_rows = []
    for row in get_all("Property Setter", order_by="name asc", fields=["name", "doc_type"]):
        if row.get("doc_type") in PS_EXCLUDE_DOCTYPES:
            continue
        ps_rows.append(clean_doc(get_doc("Property Setter", row["name"]), "Property Setter"))
    print("property setters")
    write_json("property_setter.json", ps_rows)

    # --- workflows ---------------------------------------------------------
    wf_rows = []
    for name in SADC_WORKFLOWS:
        wf_rows.append(clean_doc(get_doc("Workflow", name), "Workflow"))
    print("workflows")
    write_json("workflow.json", wf_rows)

    # --- workflow masters --------------------------------------------------
    ws_rows = [clean_doc(get_doc("Workflow State", r["name"]), "Workflow State")
               for r in get_all("Workflow State")]
    print("workflow states")
    write_json("workflow_state.json", ws_rows)

    wa_rows = [clean_doc(get_doc("Workflow Action Master", r["name"]), "Workflow Action Master")
               for r in get_all("Workflow Action Master")]
    print("workflow actions")
    write_json("workflow_action_master.json", wa_rows)

    # --- notifications -----------------------------------------------------
    nt_rows = []
    for row in get_all("Notification", order_by="name asc"):
        nt_rows.append(clean_doc(get_doc("Notification", row["name"]), "Notification"))
    print("notifications")
    write_json("notification.json", nt_rows)

    # --- print formats -----------------------------------------------------
    # These are site level print formats, not files shipped in an app, so they
    # must not be "standard" (standard formats are protected from editing and are
    # re-exported to the module folder on save).
    pf_rows = []
    for name in SADC_PRINT_FORMATS:
        row = clean_doc(get_doc("Print Format", name), "Print Format")
        row["standard"] = "No"
        pf_rows.append(row)
    print("print formats")
    write_json("print_format.json", pf_rows)

    # --- client scripts ----------------------------------------------------
    cs_rows = []
    for name in SADC_CLIENT_SCRIPTS:
        cs_rows.append(clean_doc(get_doc("Client Script", name), "Client Script"))
    print("client scripts")
    write_json("client_script.json", cs_rows)

    # --- roles -------------------------------------------------------------
    # The role is created by sadc_custom.sadc_custom.permissions.ensure_role()
    # instead of being a fixture: fixture import deletes and re-inserts documents,
    # and re-inserting a Role can drop the Has Role assignments of existing users.
    print("roles: handled by install code, no fixture written")

    # --- role permissions (applied by a patch, not a fixture) --------------
    perm_fields = [
        "read", "write", "create", "submit", "cancel", "amend", "delete",
        "report", "export", "share", "print", "email", "select",
        "set_user_permissions", "if_owner",
    ]
    rows = get_all(
        "Custom DocPerm",
        filters=[["role", "in", SADC_ROLES]],
        fields=["name", "parent", "permlevel", "role"],
    )
    DATA.mkdir(parents=True, exist_ok=True)
    # only export flags that are actually granted
    slim = []
    for row in rows:
        full = get_doc("Custom DocPerm", row["name"])
        out = {"parent": row["parent"], "permlevel": row.get("permlevel") or 0}
        for f in perm_fields:
            if full.get(f):
                out[f] = 1
        slim.append(out)
    path = DATA / "proforma_invoice_creator_permissions.json"
    path.write_text(json.dumps(slim, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"  {path.relative_to(APP_ROOT)}  ({len(slim)} permission rows)")

    print("Done. Review the JSON, then commit the app.")


if __name__ == "__main__":
    main()
