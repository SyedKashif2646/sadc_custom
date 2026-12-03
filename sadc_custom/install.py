# Copyright (c) 2026, SADC
# License: MIT. See LICENSE
"""Install hooks for the SADC Custom app."""

import frappe
from frappe import _

from sadc_custom.sadc_custom.permissions import sync_proforma_invoice_creator

# Fields that were added directly to ERPNext core DocType JSON before this app
# existed. From v1.0 onwards this app owns them as Custom Fields instead, so the
# core JSON no longer has to be patched.
# NOTE: Sales Order.skip_delivery_note and Delivery Note.custom_dimensions_section
# are standard ERPNext fields, so they are intentionally NOT listed here.
CORE_FIELD_MIGRATIONS = [
	("Sales Invoice", "sadc_ref_no"),
	("Sales Invoice", "bank_term"),
	("Sales Invoice", "bank_details"),
	("Sales Order", "sadc_ref_no"),
	# added in v1.1
	("Sales Invoice", "customer_reference"),
	("Sales Invoice", "company_cr"),
	("Sales Invoice", "delivery_date"),
	("Sales Invoice", "bank_account"),
	("Sales Invoice", "s_c_b"),
	("Sales Order", "customer_reference"),
	("Sales Order", "company_cr"),
	("Company", "company_cr"),
]


def _core_field_conflicts() -> list[str]:
	conflicts = []
	for doctype, fieldname in CORE_FIELD_MIGRATIONS:
		if frappe.db.exists("DocField", {"parent": doctype, "fieldname": fieldname}):
			conflicts.append(f"{doctype}.{fieldname}")
	return conflicts


def before_install():
	"""Fail early with an actionable message instead of a cryptic fixture error."""
	if frappe.conf.get("sadc_allow_core_field_overlap"):
		return

	conflicts = _core_field_conflicts()
	if not conflicts:
		return

	frappe.throw(
		_(
			"<p>These fields are still part of the ERPNext core DocType JSON on this site:"
			" <b>{0}</b>.</p>"
			"<p>SADC Custom ships them as Custom Fields, so they must be removed from core "
			"first. On a staging copy run:</p>"
			"<pre>cd apps/erpnext\n"
			"git checkout -- erpnext/accounts/doctype/sales_invoice/sales_invoice.json \\\n"
			"  erpnext/selling/doctype/sales_order/sales_order.json \\\n"
			"  erpnext/stock/doctype/delivery_note/delivery_note.json \\\n"
			"  erpnext/setup/doctype/company/company.json\n"
			"bench --site {1} migrate\n"
			"bench --site {1} install-app sadc_custom</pre>"
			"<p>The database columns are not dropped by migrate, so existing data stays "
			"attached to the new Custom Fields. Take a backup first. Full details: "
			"<code>docs/MIGRATION_RUNBOOK.md</code>.</p>"
		).format(", ".join(conflicts), frappe.local.site or "<site>"),
		title=_("Core field conflict"),
	)


def after_install():
	sync_proforma_invoice_creator()
	from sadc_custom.setup_workspace import ensure_home_shortcut

	ensure_home_shortcut()
	frappe.clear_cache()
	print("SADC Custom installed.")