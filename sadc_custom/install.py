# Copyright (c) 2026, SADC
# License: MIT. See LICENSE
"""Install hooks for the SADC Custom app."""

import frappe
from frappe import _

from sadc_custom.custom_fields import CUSTOM_FIELDS, make_custom_fields
from sadc_custom.compat_fields import ensure_compat_fields
from sadc_custom.sadc_custom.permissions import ensure_roles, sync_proforma_invoice_creator
from sadc_custom.setup import ensure_site_notifications

# Doctypes the fixtures reference. If one of these is missing the fixture import
# stops half way ("Skipping fixture syncing ... DocType ... not found") and the
# site ends up partially installed. Fail before anything is written instead.
#
# NOTE: "ZATCA Return Against Reference" is deliberately NOT required - it only
# exists in ksa_compliance 0.63+. The field that uses it is skipped automatically
# on 0.35 (see sadc_custom.custom_fields.make_custom_fields).
REQUIRED_DOCTYPES = [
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
	"""Fields shipped by this app that already exist as a standard DocField."""
	conflicts = []
	for doctype, fields in CUSTOM_FIELDS.items():
		for definition in fields:
			if frappe.db.exists(
				"DocField", {"parent": doctype, "fieldname": definition["fieldname"]}
			):
				conflicts.append(f"{doctype}.{definition['fieldname']}")
	return conflicts


def _check_required_doctypes():
	missing = [dt for dt in REQUIRED_DOCTYPES if not frappe.db.exists("DocType", dt)]
	if not missing:
		return

	frappe.throw(
		_(
			"<p>These DocTypes are missing on this site: <b>{0}</b>.</p>"
			"<p>They come from <b>ksa_compliance</b> and <b>hrms</b>. Install and migrate "
			"those apps before SADC Custom:</p>"
			"<pre>bench --site {1} install-app ksa_compliance\n"
			"bench --site {1} install-app hrms\n"
			"bench --site {1} migrate</pre>"
			"<p>(If the apps are already installed, they are simply not migrated yet.)</p>"
		).format(", ".join(missing), frappe.local.site or "<site>"),
		title=_("Required apps not migrated"),
	)


def before_install():
	"""Fail early with an actionable message instead of a half applied install."""
	_check_required_doctypes()

	if not frappe.conf.get("sadc_allow_core_field_overlap"):
		conflicts = _custom_field_conflicts()
		if conflicts:
			frappe.throw(
				_(
					"<p>These fields are still part of the ERPNext core DocType JSON on this "
					"site: <b>{0}</b>.</p>"
					"<p>Remove them from core first (see docs/MIGRATION_RUNBOOK.md, sections "
					"2 and 8), then:</p>"
					"<pre>bench --site {1} migrate\n"
					"bench --site {1} install-app sadc_custom</pre>"
				).format(", ".join(conflicts), frappe.local.site or "<site>"),
				title=_("Core field conflict"),
			)

	# Create the roles shipped workflows/notifications rely on *before* the
	# fixture import runs, so "Financial Manager" always exists on a new site.
	ensure_roles()


def after_install():
	make_custom_fields()
	ensure_compat_fields()
	ensure_site_notifications()
	sync_proforma_invoice_creator()

	from sadc_custom.setup_workspace import ensure_home_shortcut

	ensure_home_shortcut()
	frappe.clear_cache()
	print("SADC Custom installed.")
