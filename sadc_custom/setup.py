# Copyright (c) 2026, SADC
# License: MIT. See LICENSE
"""Idempotent setup steps that must run after every migrate.

Frappe runs ``after_migrate`` hooks **after** fixtures and after
``ksa_compliance`` re-applies its own ``custom/*.json`` (which clears the
``module`` tag and can flip ``is_standard`` back). Everything here is safe to run
on every migrate and on install.
"""

import json

import frappe

MODULE = "SADC Custom"

# Notifications that live only in the database (no template module inside any
# app). They must not be ``is_standard``: Frappe would try to import
# ``<app>.<module>.notification.<name>`` and crash with ModuleNotFoundError.
SITE_LEVEL_NOTIFICATIONS = (
	"Proforma Email Notification",
	"Proforma Email Notficaiton",
	"Proforma System Notification",
	"Sales Invoice Email Notification",
	"Sales Invoice Notification",
)


def ensure_site_notifications() -> int:
	changed = 0
	for name in SITE_LEVEL_NOTIFICATIONS:
		if not frappe.db.exists("Notification", name):
			continue
		if frappe.db.get_value("Notification", name, "is_standard"):
			frappe.db.set_value("Notification", name, "is_standard", 0, update_modified=False)
			changed += 1
	if changed:
		frappe.clear_cache()
		print(f"SADC Custom: {changed} site level notification(s) set to non-standard.")
	return changed


def ensure_property_setter_modules() -> int:
	"""Restore ``module = "SADC Custom"`` after ksa_compliance clears it."""
	path = frappe.get_app_path("sadc_custom", "fixtures", "property_setter.json")
	with open(path, encoding="utf-8") as handle:
		rows = json.load(handle)

	changed = 0
	for row in rows:
		name = row.get("name")
		if not name or not frappe.db.exists("Property Setter", name):
			continue
		if (frappe.db.get_value("Property Setter", name, "module") or None) != MODULE:
			frappe.db.set_value("Property Setter", name, "module", MODULE, update_modified=False)
			changed += 1

	if changed:
		frappe.clear_cache()
		print(f"SADC Custom: {changed} property setter(s) retagged.")
	return changed
