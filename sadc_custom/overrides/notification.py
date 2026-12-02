# Copyright (c) 2026, SADC
# License: MIT. See LICENSE
"""Notification override.

Frappe core was patched to comment out ``self.load_standard_properties(context)`` in
``Notification.send`` (the ``if self.is_standard`` branch). Making the method a no-op keeps
that behaviour without editing frappe.
"""

from frappe.email.doctype.notification.notification import Notification


class SADCNotification(Notification):
	def load_standard_properties(self, context):
		return
