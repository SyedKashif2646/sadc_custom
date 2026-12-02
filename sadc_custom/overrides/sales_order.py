# Copyright (c) 2026, SADC
# License: MIT. See LICENSE
"""Sales Order override.

ERPNext core was patched to comment out ``self.validate_delivery_date()`` inside
``SalesOrder.validate``. This subclass reproduces that: the delivery-date validation is
skipped on normal validate, but still runs from ``before_update_after_submit`` exactly as
in stock ERPNext.
"""

from erpnext.selling.doctype.sales_order.sales_order import SalesOrder


class SADCSalesOrder(SalesOrder):
	def validate(self):
		self._sadc_skip_delivery_date_validation = True
		try:
			super().validate()
		finally:
			self._sadc_skip_delivery_date_validation = False

	def validate_delivery_date(self):
		if getattr(self, "_sadc_skip_delivery_date_validation", False):
			return
		super().validate_delivery_date()
