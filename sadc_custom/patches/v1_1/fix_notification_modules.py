# Copyright (c) 2026, SADC
# License: MIT. See LICENSE
"""Restore the original module of the standard notifications shipped by this app.

Frappe's ``Notification.onload`` calls ``get_doc_module(module, doctype, name)``
for standard notifications and imports
``<app>.<module>.<doctype>.<name>.<name>``. While the fixtures set the module to
"SADC Custom", that import failed with::

    ModuleNotFoundError: No module named 'sadc_custom.sadc_custom.notification'

so the notification form could not be opened.

The notifications below belong to ERPNext / HRMS; their original modules are
restored. Two of them (``Proforma Email Notification``, ``Sales Invoice
Notification``) have no template module in ERPNext at all - they are site level
records - so they also get ``is_standard = 0``; otherwise the same import fails
(they already failed on the old site for the same reason).
"""

import frappe

MODULES = {
	"Exit Interview Scheduled": "HR",
	"Material Request Receipt Notification": "Manufacturing",
	"Notification for new fiscal year": "Accounts",
	"Proforma Email Notification": "Accounts",
	"Retention Bonus": "Payroll",
	"Sales Invoice Notification": "Accounts",
	"Training Feedback": "HR",
	"Training Scheduled": "HR",
}

SITE_LEVEL = ("Proforma Email Notification", "Sales Invoice Notification")


def execute():
	for name, module in MODULES.items():
		if frappe.db.exists("Notification", name):
			frappe.db.set_value("Notification", name, "module", module, update_modified=False)

	for name in SITE_LEVEL:
		if frappe.db.exists("Notification", name):
			frappe.db.set_value("Notification", name, "is_standard", 0, update_modified=False)

	frappe.clear_cache()
	print("SADC Custom: notification modules restored.")
