#!/usr/bin/env python3
"""
Export the SADC customisations from a Frappe/ERPNext site into this app.

READ ONLY. Only GET requests are made; nothing is written to the site.

Usage (PowerShell):
    $env:SADC_SITE="http://172.28.89.82:8001"
    $env:SADC_API_KEY="<key>"
    $env:SADC_API_SECRET="<secret>"
    python scripts/export_from_site.py

What is exported
----------------
fixtures/custom_field.json            every Custom Field with is_system_generated = 0
                                      (site owned). Fields created by ksa_compliance /
                                      hrms are skipped so app upgrades cannot clash.
fixtures/property_setter.json         all site level property setters
fixtures/workflow.json                approval workflows
fixtures/workflow_state.json          workflow state master
fixtures/workflow_action_master.json  workflow action master
fixtures/notification.json            notifications
fixtures/print_format.json            SADC print formats (forced to standard = No)
fixtures/client_script.json           client scripts
data/proforma_invoice_creator_permissions.json   role permissions (applied by a patch)

optional_fixtures/custom_field_core_overlap.json
    The two fields that are still patched into ERPNext core DocType JSON on the
    current server (Sales Order.skip_delivery_note, Delivery
    Note.custom_dimensions_section). They are NOT loaded automatically because
    they would collide with the core DocField. Copy this file into fixtures/
    only after the core JSON has been reverted - see docs/MIGRATION_RUNBOOK.md.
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
OPTIONAL = APP_ROOT / "optional_fixtures"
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
CHILD_DROP_KEYS = DROP_KEYS | {"name", "doctype", "docstatus", "modified", "idx"}

CF_FIELDS = [
    "name", "dt", "fieldname", "label", "fieldtype", "options", "insert_after",
    "hidden", "read_only", "reqd", "print_hide", "in_list_view", "default",
    "depends_on", "mandatory_depends_on", "description", "unique", "no_copy",
    "allow_on_submit", "collapsible", "translatable", "length", "precision",
    "module", "is_system_generated",
]

PS_FIELDS = [
    "name", "doc_type", "field_name", "property", "value", "property_type",
    "doctype_or_field", "row_name", "module",
]

PS_EXCLUDE_DOCTYPES = {"Unicommerce Shipment Manifest", "Sales Invoice Additional Fields"}

SADC_PRINT_FORMATS = [
    "SADC Sales Invoice",
    "SADC Sales Invoice (OLD QR)",
    "SADC Proforma Invoice",
    "sadc sale invoice print",
]

SADC_CLIENT_SCRIPTS = ["Custom Zatca Status"]

# Only site level notifications are shipped. The other six come from ERPNext /
# HRMS themselves (they have a template module folder inside those apps).
SADC_NOTIFICATIONS = [
    "Proforma Email Notification",
    "Proforma Email Notficaiton",
    "Proforma System Notification",
    "Sales Invoice Email Notification",
    "Sales Invoice Notification",
]
SADC_ROLES = ["Proforma Invoice Creator"]
SADC_WORKFLOWS = [
    "Proforma Invoice New WorkFlow",
    "Sales Invoice Workflow",
    "Proforma Workflow",
]

# Fields still living inside ERPNext core DocType JSON. Exported to
# optional_fixtures/ only (never loaded automatically).
CORE_OVERLAP_FIELDS = [
    ("Sales Order", "skip_delivery_note"),
    ("Delivery Note", "custom_dimensions_section"),
]

DOCFIELD_TO_CUSTOM_FIELD = {
    "label": "label",
    "fieldtype": "fieldtype",
    "options": "options",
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
}


def call(method: str, **params) -> dict:
    url = f"{SITE}/api/method/{method}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=90) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    return payload.get("message", payload)


def get_doc(doctype: str, name: str) -> dict:
    return call("frappe.client.get", doctype=doctype, name=name)


def names(doctype: str, filters: list | None = None) -> list[str]:
    params = {
        "doctype": doctype,
        "fields": json.dumps(["name"]),
        "limit_page_length": 1000,
        "order_by": "name asc",
    }
    if filters:
        params["filters"] = json.dumps(filters)
    return [row["name"] for row in call("frappe.client.get_list", **params)]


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


def clean_doc(doc: dict, doctype: str, force_module: bool = True) -> dict:
    out = clean(doc)
    out["doctype"] = doctype
    if force_module and "module" in doc:
        out["module"] = MODULE
    for key, value in list(out.items()):
        if isinstance(value, list):
            out[key] = [
                {k: v for k, v in row.items() if k not in CHILD_DROP_KEYS}
                for row in value
                if isinstance(row, dict)
            ]
    return out


def write_json(path: pathlib.Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(rows, indent=1, sort_keys=True, ensure_ascii=False) + "\n"
    path.write_text(text, encoding="utf-8")
    print(f"  {path.relative_to(APP_ROOT)}  ({len(rows)} records, {len(text)/1024:.1f} KB)")


def fetch_custom_fields() -> list[dict]:
    filters = [["is_system_generated", "=", 0]]
    try:
        params = {
            "doctype": "Custom Field",
            "fields": json.dumps(CF_FIELDS),
            "filters": json.dumps(filters),
            "limit_page_length": 1000,
            "order_by": "dt asc, idx asc",
        }
        return call("frappe.client.get_list", **params)
    except urllib.error.HTTPError:
        rows = [get_doc("Custom Field", name) for name in names("Custom Field")]
        return [row for row in rows if not int(row.get("is_system_generated") or 0)]


def synth_core_field(doctype: str, fieldname: str) -> dict:
    meta = get_doc("DocType", doctype)
    order = [f.get("fieldname") for f in meta.get("fields", [])]
    docfield = next((f for f in meta.get("fields", []) if f.get("fieldname") == fieldname), None)
    if not docfield:
        raise SystemExit(f"{doctype}.{fieldname} not found")

    record = {
        "doctype": "Custom Field",
        "name": f"{doctype}-{fieldname}",
        "module": MODULE,
        "dt": doctype,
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
            record[dst] = value

    index = order.index(fieldname) if fieldname in order else -1
    previous = next((order[i] for i in range(index - 1, -1, -1) if order[i]), None)
    if previous:
        record["insert_after"] = previous
    return clean(record)


def main() -> None:
    print(f"Reading from {SITE} (read only) ...")

    # --- custom fields (site owned only) -----------------------------------
    cf_rows = [clean_doc(row, "Custom Field") for row in fetch_custom_fields()]
    print("custom fields")
    write_json(FIXTURES / "custom_field.json", cf_rows)

    # --- property setters ---------------------------------------------------
    ps_rows = []
    for row in call(
        "frappe.client.get_list",
        doctype="Property Setter",
        fields=json.dumps(PS_FIELDS),
        limit_page_length=1000,
        order_by="name asc",
    ):
        if row.get("doc_type") in PS_EXCLUDE_DOCTYPES:
            continue
        ps_rows.append(clean_doc(get_doc("Property Setter", row["name"]), "Property Setter"))
    print("property setters")
    write_json(FIXTURES / "property_setter.json", ps_rows)

    # --- workflows ----------------------------------------------------------
    print("workflows")
    write_json(
        FIXTURES / "workflow.json",
        [clean_doc(get_doc("Workflow", name), "Workflow") for name in SADC_WORKFLOWS],
    )

    # --- workflow masters ---------------------------------------------------
    print("workflow states")
    write_json(
        FIXTURES / "workflow_state.json",
        [clean_doc(get_doc("Workflow State", name), "Workflow State") for name in names("Workflow State")],
    )
    print("workflow actions")
    write_json(
        FIXTURES / "workflow_action_master.json",
        [
            clean_doc(get_doc("Workflow Action Master", name), "Workflow Action Master")
            for name in names("Workflow Action Master")
        ],
    )

    # --- notifications ------------------------------------------------------
    # Keep the *original* module: Frappe imports
    # <app>.<module>.notification.<name>.<name> on form load for standard
    # notifications, so rewriting it to "SADC Custom" breaks the form.
    print("notifications")
    write_json(
        FIXTURES / "notification.json",
        [
            clean_doc(get_doc("Notification", name), "Notification", force_module=False)
            for name in SADC_NOTIFICATIONS
        ],
    )

    # --- print formats ------------------------------------------------------
    # Site level formats, not files inside an app: they must stay editable.
    print("print formats")
    pf_rows = []
    for name in SADC_PRINT_FORMATS:
        row = clean_doc(get_doc("Print Format", name), "Print Format")
        row["standard"] = "No"
        pf_rows.append(row)
    write_json(FIXTURES / "print_format.json", pf_rows)

    # --- client scripts -----------------------------------------------------
    print("client scripts")
    write_json(
        FIXTURES / "client_script.json",
        [clean_doc(get_doc("Client Script", name), "Client Script") for name in SADC_CLIENT_SCRIPTS],
    )

    # --- role permissions (applied by a patch) ------------------------------
    perm_flags = [
        "read", "write", "create", "submit", "cancel", "amend", "delete",
        "report", "export", "share", "print", "email", "select",
        "set_user_permissions",
    ]
    rows = call(
        "frappe.client.get_list",
        doctype="Custom DocPerm",
        fields=json.dumps(["name", "parent", "permlevel", "role"]),
        filters=json.dumps([["role", "in", SADC_ROLES]]),
        limit_page_length=1000,
    )
    slim = []
    for row in rows:
        full = get_doc("Custom DocPerm", row["name"])
        out = {"parent": row["parent"], "permlevel": row.get("permlevel") or 0}
        for flag in perm_flags:
            if full.get(flag):
                out[flag] = 1
        slim.append(out)
    print("role permissions")
    write_json(DATA / "proforma_invoice_creator_permissions.json", slim)

    # --- optional: core fields that are still patched -----------------------
    print("optional core-overlap fixture")
    write_json(
        OPTIONAL / "custom_field_core_overlap.json",
        [synth_core_field(doctype, fieldname) for doctype, fieldname in CORE_OVERLAP_FIELDS],
    )

    print("Done. Review the JSON, then commit the app.")


if __name__ == "__main__":
    main()
