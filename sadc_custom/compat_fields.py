# Copyright (c) 2026, SADC
# License: MIT. See LICENSE
"""Fields that older ksa_compliance versions created but newer ones may not.

On a fresh v16 site, ksa_compliance 0.63.x no longer creates some of the fields the
SADC customisations and print formats rely on (they still exist on sites that were
migrated from v14). This module creates them as Custom Fields **only when they are
missing** - an existing field (DocField or Custom Field) is never touched, so v14 /
v15 / migrated sites keep their original module and data.

Currently needed:
    Company.company_name_in_arabic  (used by the SADC invoice / proforma headers)
"""

import frappe

MODULE = "SADC Custom"

COMPAT_FIELDS = [
	{
		"doctype": "Company",
		"field": {
			"fieldname": "company_name_in_arabic",
			"label": "Company Name In Arabic",
			"fieldtype": "Data",
			"insert_after": "company_name",
		},
	},
]


def ensure_compat_fields():
	"""Create the fields above only if the installed apps did not create them."""
	created = []

	for spec in COMPAT_FIELDS:
		doctype = spec["doctype"]
		field = dict(spec["field"])
		fieldname = field["fieldname"]

		if not frappe.db.exists("DocType", doctype):
			continue
		if frappe.db.exists("DocField", {"parent": doctype, "fieldname": fieldname}):
			continue  # still a standard field
		if frappe.db.exists("Custom Field", {"dt": doctype, "fieldname": fieldname}):
			continue  # already exists (ksa / migrated site) - leave it untouched

		if field.get("insert_after") and not frappe.get_meta(doctype).get_field(field["insert_after"]):
			field.pop("insert_after")

		frappe.get_doc(
			{"doctype": "Custom Field", "dt": doctype, "module": MODULE, **field}
		).insert(ignore_permissions=True)
		created.append(f"{doctype}.{fieldname}")

	if created:
		frappe.clear_cache()
		print(f"SADC Custom: created missing compat field(s): {', '.join(created)}")

	return created
