# Copyright (c) 2026, SADC
# License: MIT. See LICENSE
"""Sales Invoice override.

The ksa_compliance cancellation block (`before_cancel` hook) and the e-invoice
generation (`on_submit`) run inside document methods. Applying our runtime patches
here - before ``super()`` - guarantees they are active in **every** process,
including ``bench console`` and ``bench execute`` where ``before_request`` /
``before_job`` never fire.
"""

from erpnext.accounts.doctype.sales_invoice.sales_invoice import SalesInvoice

from sadc_custom.runtime_patches import apply as apply_runtime_patches


class SADCSalesInvoice(SalesInvoice):
	def validate(self):
		apply_runtime_patches()
		return super().validate()

	def cancel(self):
		apply_runtime_patches()
		return super().cancel()
