# Copyright (c) 2026, SADC
# License: MIT. See LICENSE
"""Run-time replacements for edits that were made directly inside ksa_compliance 0.35.0.

Applied lazily (``before_request`` / ``before_job`` hooks) because importing ksa_compliance
while Frappe is still loading hooks would be circular. Every patch is idempotent and logs
instead of raising, so a ksa_compliance upgrade can never take the site down.

1. ``prevent_cancellation_of_sales_invoice`` -> no-op
   (ksa hooks.py had the ``before_cancel`` entries commented out for Sales Invoice / POS Invoice)
2. ``Einvoice.get_e_invoice_details`` -> also fills ``invoice.billing_references`` (a list)
3. ``e_invoice.xml`` Jinja template -> served from ``sadc_custom/templates/ksa/e_invoice.xml``

Reference diffs of the original edits are in ``docs/reference_diffs/``.
"""

import os

import frappe

_APPLIED = False
_TEMPLATE_NAME = "ksa_compliance/templates/e_invoice.xml"
_TEMPLATE_FILE = os.path.join(os.path.dirname(__file__), "templates", "ksa", "e_invoice.xml")


def apply(*args, **kwargs):
	global _APPLIED
	if _APPLIED:
		return
	try:
		_patch_cancellation_guard()
		_patch_billing_references()
		_patch_jinja_loader()
		_APPLIED = True
	except Exception:
		frappe.log_error(title="sadc_custom: ksa_compliance runtime patch failed")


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

	def get_e_invoice_details(self, invoice_type, *a, **kw):
		out = original(self, invoice_type, *a, **kw)
		if self.sales_invoice_doc.get("is_debit_note") or self.sales_invoice_doc.get("is_return"):
			billing_ref = self.result.get("invoice", {}).get("billing_reference_id")
			self.result.setdefault("invoice", {})["billing_references"] = [billing_ref] if billing_ref else []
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
			with open(_TEMPLATE_FILE, encoding="utf-8") as f:
				source = f.read()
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
