# Copyright (c) 2026, SADC
# License: MIT. See LICENSE
"""POS Invoice override - same reason as :mod:`sadc_custom.overrides.sales_invoice`.

ksa_compliance also blocks cancellation of POS Invoices; the patch has to be
applied before ``super().cancel()`` so it also works from the CLI.
"""

from erpnext.accounts.doctype.pos_invoice.pos_invoice import POSInvoice

from sadc_custom.runtime_patches import apply as apply_runtime_patches


class SADCPOSInvoice(POSInvoice):
	def validate(self):
		apply_runtime_patches()
		return super().validate()

	def cancel(self):
		apply_runtime_patches()
		return super().cancel()
