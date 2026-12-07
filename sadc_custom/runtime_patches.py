# Copyright (c) 2026, SADC
# License: MIT. See LICENSE
"""Run-time replacements for edits that were made inside ksa_compliance **0.35.x**.

These patches replicate the source edits the site used to carry:

1. ``prevent_cancellation_of_sales_invoice`` -> no-op
   (ksa hooks.py had the ``before_cancel`` entries commented out)
2. ``Einvoice.get_e_invoice_details`` -> also fills ``invoice.billing_references``
3. ``e_invoice.xml`` Jinja template -> served from ``sadc_custom/templates/ksa/e_invoice.xml``

They are applied **only on ksa_compliance 0.35.x**, lazily on the first web
request / background job. 0.63+ keeps its own (newer) implementation - patching
its internal classes/templates blind could break e-invoice generation. If you
need one of these behaviours on a newer KSA version, port it explicitly after
testing against that version.

Every patch is independent and fail-safe: one failing patch never blocks the
others and never breaks a request.
"""

import os

import frappe

from sadc_custom.compat import ksa_version

_APPLIED = False
_PATCHED_SERIES = ("0.35",)
_TEMPLATE_NAME = "ksa_compliance/templates/e_invoice.xml"
_TEMPLATE_FILE = os.path.join(os.path.dirname(__file__), "templates", "ksa", "e_invoice.xml")


def apply(*args, **kwargs):
	global _APPLIED
	if _APPLIED:
		return
	# mark first so a failure is not retried on every single request
	_APPLIED = True

	if not ksa_version().startswith(_PATCHED_SERIES):
		return

	for patch in (_patch_cancellation_guard, _patch_billing_references, _patch_jinja_loader):
		try:
			patch()
		except Exception:
			frappe.log_error(
				title=f"sadc_custom: {patch.__name__} skipped",
				message=frappe.get_traceback(),
			)


def _patch_cancellation_guard():
	from ksa_compliance.standard_doctypes import sales_invoice as ksa_si

	def prevent_cancellation_of_sales_invoice(self, method=None):
		return

	ksa_si.prevent_cancellation_of_sales_invoice = prevent_cancellation_of_sales_invoice


def _patch_billing_references():
	from ksa_compliance.output_models.e_invoice_output_model import Einvoice

	original = Einvoice.get_e_invoice_details
	if getattr(original, "_sadc_patched", False):
		return

	def get_e_invoice_details(self, invoice_type, *args, **kwargs):
		out = original(self, invoice_type, *args, **kwargs)
		try:
			if self.sales_invoice_doc.get("is_debit_note") or self.sales_invoice_doc.get("is_return"):
				billing_ref = self.result.get("invoice", {}).get("billing_reference_id")
				self.result.setdefault("invoice", {})["billing_references"] = (
					[billing_ref] if billing_ref else []
				)
		except Exception:
			# never break invoice generation because of the extra field
			frappe.log_error(
				title="sadc_custom: billing_references patch skipped",
				message=frappe.get_traceback(),
			)
		return out

	get_e_invoice_details._sadc_patched = True
	Einvoice.get_e_invoice_details = get_e_invoice_details


def _patch_jinja_loader():
	import frappe.utils.jinja as fj
	from jinja2 import BaseLoader, ChoiceLoader, TemplateNotFound

	if getattr(fj.get_jloader, "_sadc_patched", False):
		return

	class _SADCTemplateLoader(BaseLoader):
		def get_source(self, environment, template):
			if template != _TEMPLATE_NAME:
				raise TemplateNotFound(template)
			mtime = os.path.getmtime(_TEMPLATE_FILE)
			with open(_TEMPLATE_FILE, encoding="utf-8") as handle:
				source = handle.read()
			return source, _TEMPLATE_FILE, lambda: mtime == os.path.getmtime(_TEMPLATE_FILE)

	original = fj.get_jloader

	def get_jloader():
		loader = original()
		if not getattr(frappe.local, "sadc_jloader_wrapped", False):
			loader = ChoiceLoader([_SADCTemplateLoader(), loader])
			frappe.local.jloader = loader
			frappe.local.sadc_jloader_wrapped = True
		return frappe.local.jloader

	get_jloader._sadc_patched = True
	fj.get_jloader = get_jloader
