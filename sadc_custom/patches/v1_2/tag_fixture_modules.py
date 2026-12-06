# Copyright (c) 2026, SADC
# License: MIT. See LICENSE
"""Make sure every record shipped in this app's fixtures carries
``module = "SADC Custom"``.

Reason: on sites where the same custom fields / property setters already existed
before the app was installed (created manually between 2024 and 2025), fixture
import did not always re-create them, so their ``module`` stayed empty. Module is
only used by ``bench export-fixtures``, but an empty module makes it look like the
fields "were not created by the app". This patch normalises it, idempotently.
"""

import json

import frappe

MODULE = "SADC Custom"
FIXTURES = (
	("Custom Field", "custom_field.json"),
	("Property Setter", "property_setter.json"),
)


def _tag(doctype: str, filename: str) -> int:
	path = frappe.get_app_path("sadc_custom", "fixtures", filename)
	with open(path, encoding="utf-8") as handle:
		rows = json.load(handle)

	updated = 0
	for row in rows:
		name = row.get("name")
		if not name or not frappe.db.exists(doctype, name):
			continue
		if (frappe.db.get_value(doctype, name, "module") or None) != MODULE:
			frappe.db.set_value(doctype, name, "module", MODULE, update_modified=False)
			updated += 1
	return updated


def execute():
	total = 0
	for doctype, filename in FIXTURES:
		total += _tag(doctype, filename)

	frappe.clear_cache()
	print(f"SADC Custom: tagged {total} fixture records with module '{MODULE}'.")
