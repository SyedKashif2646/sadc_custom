# Copyright (c) 2026, SADC
# License: MIT. See LICENSE
"""Legacy fields required by ERPNext's own migration patches.

Some ERPNext v14 patches read fields that were deleted from the DocType JSON in
v15/v16. When a v14 database is restored on a newer bench and migrated, the patch
crashes with ``Field ... does not exist on ...`` because schema sync already
applied the new DocType definition.

This module re-creates only those legacy fields, as **Custom Fields**, and only
while the patch that needs them is still pending. On a v14 site (field still in
the DocType) or on a fresh v16 site (patch already marked completed) nothing is
added.

Currently needed by:
    erpnext.patches.v14_0.single_to_multi_dunning
        -> Accounts Settings.acc_frozen_upto
"""

import json

import frappe
from frappe import _

MODULE = "SADC Custom"

LEGACY_FIELDS = [
	{
		"doctype": "Accounts Settings",
		"erpnext_module": "accounts",
		"needed_by_patch": "erpnext.patches.v14_0.single_to_multi_dunning",
		"field": {
			"fieldname": "acc_frozen_upto",
			"label": "Accounts Frozen Till Date",
			"fieldtype": "Date",
			"insert_after": "period_closing_settings_section",
			"description": (
				"Accounting entries are frozen up to this date (legacy field kept for "
				"ERPNext's v14 -> v16 dunning patch)."
			),
		},
	},
]


def _target_json_has_field(spec) -> bool:
	"""True when the installed ERPNext version still defines the field itself."""
	try:
		path = frappe.get_app_path(
			"erpnext",
			spec["erpnext_module"],
			"doctype",
			frappe.scrub(spec["doctype"]),
			frappe.scrub(spec["doctype"]) + ".json",
		)
		with open(path, encoding="utf-8") as handle:
			data = json.load(handle)
		return any(
			field.get("fieldname") == spec["field"]["fieldname"]
			for field in data.get("fields", [])
		)
	except Exception:
		# If we cannot read the JSON, be conservative: do not touch anything.
		return True


def _is_needed(spec) -> bool:
	patch = spec.get("needed_by_patch")
	if patch and frappe.db.exists("Patch Log", patch):
		return False  # the patch already ran; field is not required
	return True


def ensure_legacy_fields():
	"""Idempotent: create the legacy custom fields that a pending patch needs."""
	created = []
	for spec in LEGACY_FIELDS:
		if not frappe.db.exists("DocType", spec["doctype"]):
			continue
		if not _is_needed(spec):
			continue
		if _target_json_has_field(spec):
			continue  # this ERPNext version still ships the field as a DocField

		doctype = spec["doctype"]
		field = dict(spec["field"])
		name = f"{doctype}-{field['fieldname']}"

		if frappe.db.exists("Custom Field", name):
			continue

		# A v14 DocField with the same name may still be in the database while
		# the code is already v16. Sync this one DocType first so the old field
		# is removed (Single doctype values live in tabSingles and are untouched).
		if frappe.db.exists("DocField", {"parent": doctype, "fieldname": field["fieldname"]}):
			try:
				frappe.reload_doc(spec["erpnext_module"], "doctype", frappe.scrub(doctype))
				frappe.clear_cache(doctype=doctype)
			except Exception:
				frappe.log_error(
					title=f"sadc_custom: could not prep {doctype} for legacy field",
					message=frappe.get_traceback(),
				)

		if frappe.db.exists("DocField", {"parent": doctype, "fieldname": field["fieldname"]}):
			frappe.logger("sadc_custom").info(
				f"[legacy_fields] {doctype}.{field['fieldname']} still exists as DocField; skipped"
			)
			continue

		if field.get("insert_after") and not frappe.get_meta(doctype).get_field(field["insert_after"]):
			field.pop("insert_after")

		frappe.get_doc(
			{"doctype": "Custom Field", "dt": doctype, "module": MODULE, **field}
		).insert(ignore_permissions=True)
		created.append(name)

	if created:
		frappe.clear_cache()
		print(f"SADC Custom: created legacy field(s) {', '.join(created)}")

	return created
