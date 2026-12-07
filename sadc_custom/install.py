# Copyright (c) 2026, SADC
# License: MIT. See LICENSE
"""Install hooks for the SADC Custom app."""

import json

import frappe
from frappe import _

from sadc_custom.sadc_custom.permissions import sync_proforma_invoice_creator

CUSTOM_FIELD_FIXTURE = "fixtures/custom_field.json"

# Doctypes that the fixtures reference. If one of these is missing the fixture
# import aborts half way ("Skipping fixture syncing from the file
# custom_field.json. Reason: DocType ... not found") and the site ends up with a
# partially installed app. Fail before anything is written instead.
REQUIRED_DOCTYPES = [
	"ZATCA Return Against Reference",
	"Additional Buyer IDs",
	"Additional Seller IDs",
	"Sales Invoice Additional Fields",
	"Employee",
	"Salary Slip",
]

# NOTE: Sales Order.skip_delivery_note and Delivery Note.custom_dimensions_section
# are NOT shipped by this app. skip_delivery_note is a standard ERPNext field in
# every supported version; custom_dimensions_section is a standard ERPNext v14
# field (removed in v15). Neither is a SADC customisation.


def _custom_field_conflicts() -> list[str]:
	"""Fields shipped by this app that already exist as a standard DocField.

	Frappe refuses to create a Custom Field while the same fieldname is still part
	of the DocType JSON, so fail before anything is written.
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


def _check_required_doctypes():
	missing = [dt for dt in REQUIRED_DOCTYPES if not frappe.db.exists("DocType", dt)]
	if not missing:
		return

	frappe.throw(
		_(
			"<p>These DocTypes are missing on this site: <b>{0}</b>.</p>"
			"<p>They come from <b>ksa_compliance</b> and <b>hrms</b>. Install and migrate "
			"those apps before SADC Custom, otherwise the fixture import stops half way:</p>"
			"<pre>bench --site {1} install-app ksa_compliance\n"
			"bench --site {1} install-app hrms\n"
			"bench --site {1} migrate</pre>"
			"<p>(If the apps are already installed, they are simply not migrated yet - the "
			"<code>bench migrate</code> above is enough.)</p>"
		).format(", ".join(missing), frappe.local.site or "<site>"),
		title=_("Required apps not migrated"),
	)


def before_install():
	"""Fail early with an actionable message instead of a half applied install."""
	if not frappe.conf.get("sadc_allow_core_field_overlap"):
		conflicts = _custom_field_conflicts()
		if conflicts:
			frappe.throw(
				_(
					"<p>These fields are still part of the ERPNext core DocType JSON on this "
					"site: <b>{0}</b>.</p>"
					"<p>SADC Custom ships them as Custom Fields, so they must be removed from "
					"core first. Run the <code>git checkout</code> commands from "
					"<code>docs/MIGRATION_RUNBOOK.md</code> (sections 2 and 8), then:</p>"
					"<pre>bench --site {1} migrate\n"
					"bench --site {1} install-app sadc_custom</pre>"
					"<p>The database columns are not dropped by migrate, so existing data stays "
					"attached to the new Custom Fields. Take a backup first.</p>"
				).format(", ".join(conflicts), frappe.local.site or "<site>"),
				title=_("Core field conflict"),
			)

	_check_required_doctypes()


def after_install():
	sync_proforma_invoice_creator()

	from sadc_custom.setup_workspace import ensure_home_shortcut

	ensure_home_shortcut()
	frappe.clear_cache()
	print("SADC Custom installed.")
