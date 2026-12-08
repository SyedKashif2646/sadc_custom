# Copyright (c) 2026, SADC
# License: MIT. See LICENSE
"""Run-time replacements for edits that used to live inside ksa_compliance source.

Applied from three places so they survive every way the code can run:

* ``before_request`` / ``before_job``  - web requests and background jobs
* **import time of** ``hooks.py``      - covers ``bench console`` / ``bench execute``
  (those do not fire ``before_request``)
* ``after_migrate``                     - migrate / install processes

What is patched
---------------
1. ``prevent_cancellation_of_sales_invoice`` -> no-op
   (the site used to comment out the ksa ``before_cancel`` hooks)
2. ``Einvoice.get_e_invoice_details`` -> also fills ``invoice.billing_references``
3. ``e_invoice.xml`` Jinja template -> served from ``sadc_custom/templates/ksa/e_invoice.xml``

Version policy
--------------
Patches 1 and 2 are **feature detected** and applied on every ksa_compliance
version. Patch 3 (the XML template) is only applied on **0.35.x** - newer KSA
versions changed the template/model and overriding it blind could break e-invoice
generation; a warning is logged instead of silently doing nothing.

Everything is idempotent and fail-safe: one failing patch never blocks the others
and never breaks a request. ``status()`` tells you what actually got applied.
"""

import os

import frappe

from sadc_custom.compat import ksa_version

_APPLIED = False
_TEMPLATE_SERIES = ("0.35",)
_TEMPLATE_NAME = "ksa_compliance/templates/e_invoice.xml"
_TEMPLATE_FILE = os.path.join(os.path.dirname(__file__), "templates", "ksa", "e_invoice.xml")

_PATCHED = {"cancellation": False, "billing_references": False, "template": False}
_WARNED = set()


def _warn_once(key: str, message: str):
	if key in _WARNED:
		return
	_WARNED.add(key)
	try:
		frappe.logger("sadc_custom").info(f"[runtime_patches] {message}")
	except Exception:
		pass


def apply(*args, **kwargs):
	global _APPLIED
	if _APPLIED:
		return
	# Do not mark applied when there is no site/db yet (e.g. `bench version`),
	# otherwise a later request in the same process would never patch.
	if not getattr(frappe.local, "site", None) or not getattr(frappe.local, "db", None):
		return
	_APPLIED = True

	version = ksa_version()

	for name, patch in (
		("cancellation", _patch_cancellation_guard),
		("billing_references", _patch_billing_references),
	):
		try:
			patched = patch()
			_PATCHED[name] = bool(patched)
			if not patched:
				_warn_once(name, f"{name} patch skipped (not available in ksa_compliance {version})")
		except Exception:
			frappe.log_error(
				title=f"sadc_custom: {name} patch failed",
				message=frappe.get_traceback(),
			)

	if version.startswith(_TEMPLATE_SERIES):
		try:
			_PATCHED["template"] = bool(_patch_jinja_loader())
		except Exception:
			frappe.log_error(
				title="sadc_custom: e_invoice.xml template patch failed",
				message=frappe.get_traceback(),
			)
	else:
		_warn_once(
			"template",
			f"e_invoice.xml template override not applied on ksa_compliance {version} "
			f"(only {', '.join(_TEMPLATE_SERIES)}.x is supported). "
			"Re-check this after a ksa upgrade.",
		)


def status() -> dict:
	return {
		"ksa_version": ksa_version(),
		"applied": _APPLIED,
		"patches": dict(_PATCHED),
		"template_series": list(_TEMPLATE_SERIES),
	}


def _patch_cancellation_guard():
	from ksa_compliance.standard_doctypes import sales_invoice as ksa_si

	if not hasattr(ksa_si, "prevent_cancellation_of_sales_invoice"):
		return False

	def prevent_cancellation_of_sales_invoice(self, method=None):
		return

	ksa_si.prevent_cancellation_of_sales_invoice = prevent_cancellation_of_sales_invoice
	return True


def _fill_billing_references(invoice: dict) -> bool:
	"""Fill ``invoice['billing_references']`` only when the original left it empty.

	ksa_compliance 0.63+ already builds this list (from ``return_against`` and
	additional references). Overwriting it with a non-existent
	``billing_reference_id`` would erase the BillingReference of credit/debit
	notes, which ZATCA can reject.
	"""
	if invoice.get("billing_references"):
		return False
	billing_ref = invoice.get("billing_reference_id")
	if not billing_ref:
		return False
	invoice["billing_references"] = [billing_ref]
	return True


def _patch_billing_references():
	try:
		from ksa_compliance.output_models.e_invoice_output_model import Einvoice
	except ImportError:
		return False

	original = getattr(Einvoice, "get_e_invoice_details", None)
	if original is None:
		return False
	if getattr(original, "_sadc_patched", False):
		return True

	def get_e_invoice_details(self, invoice_type, *args, **kwargs):
		out = original(self, invoice_type, *args, **kwargs)
		try:
			invoice = self.result.setdefault("invoice", {})
			_fill_billing_references(invoice)
		except Exception:
			# never break invoice generation because of the extra field
			frappe.log_error(
				title="sadc_custom: billing_references patch skipped",
				message=frappe.get_traceback(),
			)
		return out

	get_e_invoice_details._sadc_patched = True
	Einvoice.get_e_invoice_details = get_e_invoice_details
	return True


def _patch_jinja_loader():
	import frappe.utils.jinja as fj
	from jinja2 import BaseLoader, ChoiceLoader, TemplateNotFound

	if getattr(fj.get_jloader, "_sadc_patched", False):
		return True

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
	return True
