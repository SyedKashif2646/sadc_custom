# Copyright (c) 2026, SADC
# License: MIT. See LICENSE
"""Install hooks for the SADC Custom app."""

import json

import frappe
from frappe import _

from sadc_custom.sadc_custom.permissions import sync_proforma_invoice_creator

CUSTOM_FIELD_FIXTURE = "fixtures/custom_field.json"

# NOTE: Sales Order.skip_delivery_note and Delivery Note.custom_dimensions_section
# are NOT shipped by this app. skip_delivery_note is a standard ERPNext field in
# every supported version; custom_dimensions_section is a standard ERPNext v14
# field (removed in v15). Neither is a SADC customisation.
# Sales Invoice.sadc_ref_no / bank_term / bank_details and Sales Order.sadc_ref_no
# are real Custom Fields (v1.0), plus the v1.1 fields, and are all covered by the
# fixture driven check below.


def _custom_field_conflicts() -> list[str]:
	"""Fields shipped by this app that already exist as a standard DocField.

	Frappe refuses to create a Custom Field while the same fieldname is still part
	of the DocType JSON, and a half applied fixture import is the worst outcome, so
	fail before anything is written.
	"""
	path = frappe.get_app_path("sadc_custom", *CUSTOM_FIELD_FIXTURE.split("/"))
	with open(path, encoding="utf-8") as handle:
		rows = json.load(handle)

	conflicts = []
	for row in rows:
		if frappe.db.exists(
			"DocField", {"parent": row["dt"], "fieldname": row["fieldname"]}
		):
			conflicts.append(f"{row['dt']}.{row['fieldname']}")
	return conflicts


def before_install():
	"""Fail early with an actionable message instead of a cryptic fixture error."""
	if frappe.conf.get("sadc_allow_core_field_overlap"):
		return

	conflicts = _custom_field_conflicts()
	if not conflicts:
		return

	frappe.throw(
		_(
			"<p>These fields are still part of the ERPNext core DocType JSON on this site:"
			" <b>{0}</b>.</p>"
			"<p>SADC Custom ships them as Custom Fields, so they must be removed from core "
			"first. On a staging copy run the <code>git checkout</code> commands from "
			"<code>docs/MIGRATION_RUNBOOK.md</code> (sections 2 and 8), then:</p>"
			"<pre>bench --site {1} migrate\n"
			"bench --site {1} install-app sadc_custom</pre>"
			"<p>The database columns are not dropped by migrate, so existing data stays "
			"attached to the new Custom Fields. Take a backup first.</p>"
		).format(", ".join(conflicts), frappe.local.site or "<site>"),
		title=_("Core field conflict"),
	)


def after_install():
	sync_proforma_invoice_creator()

	from sadc_custom.setup_workspace import ensure_home_shortcut

	ensure_home_shortcut()
	frappe.clear_cache()
	print("SADC Custom installed.")
