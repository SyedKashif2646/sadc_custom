#!/usr/bin/env python3
"""
Read-only comparison of two Frappe/ERPNext sites (live vs local).

Compares *customisation definitions*, not business documents:
  - installed apps + versions
  - Custom Fields (all)
  - Property Setters (all)
  - Workflow + states/transitions, Workflow State / Action masters
  - Notifications (with recipients)
  - Print Formats (metadata + sha1 of html)
  - Client Scripts (metadata + sha1 of script)
  - SADC roles and their Custom DocPerm rows
  - fields patched directly into core DocType JSON (sadc_ref_no etc.)
  - Module Defs

Never writes to either site. Only GET requests.

Usage (PowerShell):
    $env:A_URL="https://sadc.metadaftr.com"; $env:A_KEY="..."; $env:A_SECRET="..."
    $env:B_URL="http://sadc.local:8000";     $env:B_KEY="..."; $env:B_SECRET="..."
    python scripts/compare_sites.py
    python scripts/compare_sites.py --out comparison-report.md
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

SADC_ROLES = ["Proforma Invoice Creator"]

WATCH_FIELDS = {
    "Sales Invoice": ["sadc_ref_no", "bank_term", "bank_details", "zatca", "zatca_integration"],
    "Sales Order": ["sadc_ref_no", "skip_delivery_note"],
    "Delivery Note": ["custom_dimensions_section"],
    "Customer": ["custom_b2c"],
}

CF_FIELDS = [
    "name", "dt", "fieldname", "label", "fieldtype", "options", "insert_after",
    "hidden", "read_only", "reqd", "print_hide", "in_list_view", "default",
    "depends_on", "mandatory_depends_on", "description", "unique", "no_copy",
    "allow_on_submit", "collapsible", "translatable", "length", "precision",
]

PS_FIELDS = [
    "name", "doc_type", "field_name", "property", "value", "property_type",
    "doctype_or_field", "row_name",
]


class Site:
    def __init__(self, label, url, key, secret):
        self.label = label
        self.url = url.rstrip("/")
        self.headers = {
            "Authorization": f"token {key}:{secret}",
            "Accept": "application/json",
        }

    def call(self, method, **params):
        url = f"{self.url}/api/method/{method}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers=self.headers)
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")[:300]
            raise RuntimeError(f"{self.label}: {method} -> HTTP {exc.code}: {body}") from exc
        return payload.get("message", payload) if isinstance(payload, dict) else payload

    def get_list(self, doctype, fields=None, filters=None, limit=1000, order_by=None):
        params = {
            "doctype": doctype,
            "fields": json.dumps(fields or ["name"]),
            "limit_page_length": limit,
        }
        if filters:
            params["filters"] = json.dumps(filters)
        if order_by:
            params["order_by"] = order_by
        return self.call("frappe.client.get_list", **params)

    def get_doc(self, doctype, name):
        return self.call("frappe.client.get", doctype=doctype, name=name)

    def names(self, doctype):
        return [row["name"] for row in self.get_list(doctype, ["name"])]


def sha1(value):
    return hashlib.sha1((value or "").encode("utf-8")).hexdigest()[:12]


def fetch_with_fallback(site, doctype, rich_fields):
    """Try one get_list with all columns; fall back to name + get_doc."""
    try:
        return site.get_list(doctype, rich_fields)
    except RuntimeError:
        return [site.get_doc(doctype, name) for name in site.names(doctype)]


def collect(site: Site) -> dict:
    print(f"  reading {site.label} ({site.url}) ...", flush=True)
    data = {}

    data["apps"] = {
        app: f"{meta.get('version')} ({meta.get('branch')})"
        for app, meta in (site.call("frappe.utils.change_log.get_versions") or {}).items()
    }

    data["custom_fields"] = {
        (row["dt"], row["fieldname"]): {
            k: row.get(k)
            for k in CF_FIELDS
            if k not in ("name", "dt", "fieldname", "module")
        }
        for row in fetch_with_fallback(site, "Custom Field", CF_FIELDS)
    }

    data["property_setters"] = {
        (row["doc_type"], row.get("field_name") or "", row["property"]): {
            "value": row.get("value"),
            "property_type": row.get("property_type"),
            "doctype_or_field": row.get("doctype_or_field"),
        }
        for row in fetch_with_fallback(site, "Property Setter", PS_FIELDS)
    }

    workflows = {}
    for name in site.names("Workflow"):
        doc = site.get_doc("Workflow", name)
        workflows[name] = {
            "document_type": doc.get("document_type"),
            "is_active": doc.get("is_active"),
            "workflow_state_field": doc.get("workflow_state_field"),
            "states": sorted(
                (s.get("state"), int(s.get("doc_status") or 0), s.get("allow_edit"), int(s.get("is_optional_state") or 0))
                for s in doc.get("states", [])
            ),
            "transitions": sorted(
                (t.get("state"), t.get("action"), t.get("next_state"), t.get("allowed"), int(t.get("allow_self_approval") or 0))
                for t in doc.get("transitions", [])
            ),
        }
    data["workflows"] = workflows

    data["workflow_states"] = {n: {} for n in site.names("Workflow State")}
    data["workflow_actions"] = {n: {} for n in site.names("Workflow Action Master")}

    notifications = {}
    for name in site.names("Notification"):
        doc = site.get_doc("Notification", name)
        notifications[name] = {
            "document_type": doc.get("document_type"),
            "event": doc.get("event"),
            "enabled": doc.get("enabled"),
            "channel": doc.get("channel"),
            "condition": doc.get("condition"),
            "recipients": sorted(
                tuple(
                    (key, str(rec.get(key)))
                    for key in ("receiver_by_document_field", "receiver_by_role", "receiver_by_email")
                    if rec.get(key)
                )
                for rec in doc.get("recipients", [])
            ),
        }
    data["notifications"] = notifications

    print_formats = {}
    for name in site.names("Print Format"):
        doc = site.get_doc("Print Format", name)
        print_formats[name] = {
            "doc_type": doc.get("doc_type"),
            "standard": doc.get("standard"),
            "custom_format": doc.get("custom_format"),
            "disabled": doc.get("disabled"),
            "html_sha": sha1(doc.get("html")),
        }
    data["print_formats"] = print_formats

    client_scripts = {}
    for name in site.names("Client Script"):
        doc = site.get_doc("Client Script", name)
        client_scripts[name] = {
            "dt": doc.get("dt"),
            "view": doc.get("view"),
            "enabled": doc.get("enabled"),
            "script_sha": sha1(doc.get("script")),
        }
    data["client_scripts"] = client_scripts

    data["modules"] = {
        row["name"]: row.get("app_name")
        for row in site.get_list("Module Def", ["name", "app_name"])
    }

    data["roles"] = {name: {} for name in SADC_ROLES if name in site.names("Role")}

    perms = site.get_list(
        "Custom DocPerm",
        ["name", "parent", "permlevel", "role"],
        filters=[["role", "in", SADC_ROLES]],
    )
    docperms = {}
    for row in perms:
        full = site.get_doc("Custom DocPerm", row["name"])
        docperms[(row["parent"], int(row.get("permlevel") or 0))] = {
            flag: int(full.get(flag) or 0)
            for flag in (
                "read", "write", "create", "submit", "cancel", "amend", "delete",
                "report", "export", "share", "print", "email", "select",
                "set_user_permissions",
            )
        }
    data["docperms"] = docperms

    core = {}
    for doctype, fieldnames in WATCH_FIELDS.items():
        try:
            meta = site.get_doc("DocType", doctype)
        except RuntimeError:
            continue
        standard = {f.get("fieldname") for f in meta.get("fields", [])}
        custom = {row["fieldname"] for row in site.get_list("Custom Field", ["fieldname"], filters=[["dt", "=", doctype]], limit=1000)}
        for fieldname in fieldnames:
            if fieldname in standard:
                core[(doctype, fieldname)] = "DocField (core JSON)"
            elif fieldname in custom:
                core[(doctype, fieldname)] = "Custom Field"
            else:
                core[(doctype, fieldname)] = "absent"
    data["core_fields"] = core

    return data


def compare(a: dict, b: dict, title: str, key_fmt=str) -> tuple[list[str], int]:
    lines = [f"\n### {title}\n"]
    a_keys, b_keys = set(a), set(b)
    missing = sorted(a_keys - b_keys)
    extra = sorted(b_keys - a_keys)
    changed = []
    for key in sorted(a_keys & b_keys):
        av, bv = a[key], b[key]
        if av == bv:
            continue
        if isinstance(av, dict) and isinstance(bv, dict):
            fields = sorted(set(av) | set(bv))
            diffs = {
                f: (av.get(f), bv.get(f))
                for f in fields
                if av.get(f) != bv.get(f)
            }
        else:
            diffs = {"value": (av, bv)}
        if diffs:
            changed.append((key, diffs))

    if not (missing or extra or changed):
        lines.append("Same.\n")
        return lines, 0

    lines.append(f"| | count |\n|---|---:|")
    lines.append(f"| live only | {len(missing)} |")
    lines.append(f"| local only | {len(extra)} |")
    lines.append(f"| different | {len(changed)} |\n")

    if missing:
        lines.append("**Live mein hai, local mein nahi:**\n")
        lines += [f"- `{key_fmt(k)}`" for k in missing]
        lines.append("")
    if extra:
        lines.append("**Local mein extra hai:**\n")
        lines += [f"- `{key_fmt(k)}`" for k in extra]
        lines.append("")
    if changed:
        lines.append("**Different values:**\n")
        for key, diffs in changed:
            lines.append(f"- `{key_fmt(key)}`")
            for field, (live_value, local_value) in diffs.items():
                lines.append(f"    - `{field}`: live=`{str(live_value)[:120]}` | local=`{str(local_value)[:120]}`")
        lines.append("")

    return lines, len(missing) + len(extra) + len(changed)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="comparison-report.md")
    args = parser.parse_args()

    required = ["A_URL", "A_KEY", "A_SECRET", "B_URL", "B_KEY", "B_SECRET"]
    missing = [name for name in required if not os.environ.get(name)]
    if missing:
        sys.exit("Set environment variables: " + ", ".join(missing))

    live = Site("LIVE", os.environ["A_URL"], os.environ["A_KEY"], os.environ["A_SECRET"])
    local = Site("LOCAL", os.environ["B_URL"], os.environ["B_KEY"], os.environ["B_SECRET"])

    print("Collecting (read only) ...")
    a = collect(live)
    b = collect(local)

    sections = [
        ("custom_fields", "Custom Fields", lambda k: f"{k[0]} / {k[1]}"),
        ("property_setters", "Property Setters", lambda k: f"{k[0]} / {k[1] or '(doctype)'} / {k[2]}"),
        ("workflows", "Workflows", str),
        ("workflow_states", "Workflow States", str),
        ("workflow_actions", "Workflow Action Masters", str),
        ("notifications", "Notifications", str),
        ("print_formats", "Print Formats", str),
        ("client_scripts", "Client Scripts", str),
        ("modules", "Module Defs", str),
        ("roles", "SADC roles", str),
        ("docperms", "Custom DocPerm rows", lambda k: f"{k[0]} (permlevel {k[1]})"),
        ("core_fields", "Core DocType fields (sadc_* patches)", lambda k: f"{k[0]} / {k[1]}"),
    ]

    lines = [
        "# LIVE vs LOCAL comparison",
        "",
        f"- LIVE : {live.url}",
        f"- LOCAL: {local.url}",
        "",
        "## Apps",
        "",
        "| App | LIVE | LOCAL |",
        "|---|---|---|",
    ]
    for app in sorted(set(a["apps"]) | set(b["apps"])):
        lines.append(f"| {app} | {a['apps'].get(app, '—')} | {b['apps'].get(app, '—')} |")

    summary = {"Same": [], "Different": []}
    for key, title, fmt in sections:
        block, diff_count = compare(a[key], b[key], title, fmt)
        lines += block
        (summary["Different"] if diff_count else summary["Same"]).append(title)

    lines += [
        "\n## Summary\n",
        f"- Same: {', '.join(summary['Same']) or '—'}",
        f"- Different: {', '.join(summary['Different']) or '—'}",
        "",
        "> Note: `print_formats` compares sha1 of HTML; `client_scripts` compares sha1 of the script body.",
        "> File based customisations (`hooks.py`, `doctype_js` JS files, Python overrides) cannot be",
        "> compared over the API — diff the app folders on disk for those.",
        "",
    ]

    report = "\n".join(lines)
    with open(args.out, "w", encoding="utf-8") as handle:
        handle.write(report)

    print(report)
    print(f"\nSaved to {args.out}")


if __name__ == "__main__":
    main()
