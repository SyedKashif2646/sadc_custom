# Copyright (c) 2026, SADC
# License: MIT. See LICENSE
"""Role and permission bootstrap for SADC Custom.

Role permissions live in ``Custom DocPerm`` (a child table), which cannot be
shipped as a regular fixture. They are stored as JSON in
``sadc_custom/data/proforma_invoice_creator_permissions.json`` and applied here.
"""

import json

import frappe

ROLE = "Proforma Invoice Creator"
FINANCIAL_MANAGER_ROLE = "Financial Manager"
PERMISSION_FILE = "proforma_invoice_creator_permissions.json"

PERMISSION_FLAGS = [
	"read",
	"write",
	"create",
	"submit",
	"cancel",
	"amend",
	"delete",
	"report",
	"export",
	"share",
	"print",
	"email",
	"select",
	"set_user_permissions",
]


def ensure_role(role_name: str = ROLE) -> bool:
	"""Create a desk role when it is missing.  Returns ``True`` when created."""
	if frappe.db.exists("Role", role_name):
		return False

	frappe.get_doc(
		{
			"doctype": "Role",
			"role_name": role_name,
			"desk_access": 1,
		}
	).insert(ignore_permissions=True)
	frappe.clear_cache()
	return True


def ensure_roles() -> None:
	"""Roles referenced by the shipped workflows and notifications.

	ERPNext does not provide these roles on every site (in particular on a fresh
	test site), and a missing role leaves the workflow/notification references
	dangling.  Idempotent, so it is safe on every install and migrate.
	"""
	for role_name in (ROLE, FINANCIAL_MANAGER_ROLE):
		ensure_role(role_name)


def sync_proforma_invoice_creator() -> int:
	"""Create the role and its Custom DocPerm rows if they are missing.

	Idempotent: safe to run on every install / migrate.
	"""
	ensure_roles()

	path = frappe.get_app_path("sadc_custom", "data", PERMISSION_FILE)
	with open(path, encoding="utf-8") as handle:
		rows = json.load(handle)

	created = 0
	for row in rows:
		doctype = row.get("parent")
		permlevel = int(row.get("permlevel") or 0)

		if not doctype or not frappe.db.exists("DocType", doctype):
			continue

		if frappe.db.exists(
			"Custom DocPerm",
			{"parent": doctype, "role": ROLE, "permlevel": permlevel},
		):
			continue

		doc = frappe.get_doc(
			{
				"doctype": "Custom DocPerm",
				"parent": doctype,
				"parenttype": "DocType",
				"parentfield": "permissions",
				"role": ROLE,
				"permlevel": permlevel,
			}
		)
		for flag in PERMISSION_FLAGS:
			doc.set(flag, 1 if row.get(flag) else 0)
		doc.save(ignore_permissions=True)
		created += 1

	if created:
		frappe.clear_cache()
		print(f"SADC Custom: added {created} permission rows for role '{ROLE}'.")

	return created
