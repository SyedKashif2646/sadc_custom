# Copyright (c) 2026, SADC
# License: MIT. See LICENSE
"""Whitelisted SADC methods used by ``public/js/sales_invoice.js``.

These used to be patched straight into ERPNext / ksa_compliance source files:

* ``attach_xml_to_pdf``  - was appended to ``erpnext/accounts/doctype/sales_invoice/sales_invoice.py``
* ``download_xml``       - was a rewrite inside ksa_compliance's ``sales_invoice_additional_fields.py``
* ``create_sales_invoice_additional_fields_doctype_khayam`` - was added to
  ``ksa_compliance/standard_doctypes/sales_invoice.py``

Both ksa_compliance 0.35.x and 0.63.x are supported through
:mod:`sadc_custom.compat` (feature detection, not version strings).
"""

from io import BytesIO

import frappe
from frappe import _

from sadc_custom.compat import (
	ADDITIONAL_FIELDS,
	get_additional_fields,
	get_signed_xml,
	xml_files_for_invoice,
)


def _embed_xml_in_pdf(pdf_bytes: bytes, files: list[tuple[str, bytes]]) -> bytes:
	"""Embed the XML files in the PDF, using PyMuPDF when available."""
	try:
		import fitz  # PyMuPDF
	except ImportError:
		fitz = None

	if fitz:
		document = fitz.open(stream=pdf_bytes, filetype="pdf")
		for file_name, content in files:
			document.embfile_add(file_name, content)
		document.set_metadata(
			{
				"title": "INVOICE",
				"subject": "Embedded XML Invoice",
				"keywords": "Invoice, PDF/A-3, XML",
				"producer": "SADC Custom",
				"author": frappe.session.user,
			}
		)
		output = document.tobytes()
		document.close()
		return output

	# Fallback for benches without PyMuPDF
	try:
		from pypdf import PdfWriter
	except ImportError:  # pragma: no cover
		frappe.throw(
			_("PyMuPDF (or pypdf) is required to embed the XML in the PDF. Run: pip install PyMuPDF")
		)

	writer = PdfWriter(clone_from=BytesIO(pdf_bytes))
	for file_name, content in files:
		writer.add_attachment(file_name, content)
	buffer = BytesIO()
	writer.write(buffer)
	return buffer.getvalue()


@frappe.whitelist()
def attach_xml_to_pdf(docname: str, doctype: str = "Sales Invoice"):
	"""Render the invoice PDF with the ZATCA XML embedded and attach it.

	Returns ``{"file_url": ...}`` which is what the form script expects.
	"""
	if doctype not in ("Sales Invoice", "POS Invoice"):
		frappe.throw(_("Unsupported DocType: {0}").format(doctype))

	frappe.has_permission(doctype, "read", docname, throw=True)

	xml_files = xml_files_for_invoice(docname, doctype)
	if not xml_files:
		frappe.throw(
			_("No ZATCA XML found for {0}. Generate the e-invoice first.").format(
				frappe.bold(docname)
			)
		)

	html = frappe.get_print(doctype, docname)
	pdf_bytes = _embed_xml_in_pdf(frappe.utils.pdf.get_pdf(html), xml_files)

	from frappe.utils.file_manager import save_file

	file_doc = save_file(f"{docname}.pdf", pdf_bytes, doctype, docname, is_private=True)
	return {"file_url": file_doc.file_url}


@frappe.whitelist()
def download_xml(id: str):
	"""Download the ZATCA XML of a Sales Invoice Additional Fields document and
	attach it to the invoice (``<name>.xml``, private) when it is not there yet."""
	frappe.has_permission(ADDITIONAL_FIELDS, "read", id, throw=True)

	siaf = frappe.get_doc(ADDITIONAL_FIELDS, id)
	xml_content = get_signed_xml(siaf)
	if not xml_content:
		frappe.throw(_("No XML content found to download."))

	file_name = f"{siaf.name}.xml"
	invoice_name = siaf.get("sales_invoice")
	already_attached = invoice_name and frappe.db.exists(
		"File",
		{
			"file_name": file_name,
			"attached_to_doctype": "Sales Invoice",
			"attached_to_name": invoice_name,
		},
	)

	if not already_attached and invoice_name:
		try:
			frappe.get_doc(
				{
					"doctype": "File",
					"file_name": file_name,
					"attached_to_doctype": "Sales Invoice",
					"attached_to_name": invoice_name,
					"is_private": 1,
					"content": xml_content,
				}
			).insert(ignore_permissions=True)
			frappe.db.commit()
		except Exception as exc:
			frappe.log_error(
				title="SADC: XML attachment failed",
				message=f"{file_name}\n{frappe.get_traceback()}",
			)
			frappe.throw(_("Could not attach the XML file: {0}").format(str(exc)))

	frappe.response.filename = file_name
	frappe.response.filecontent = xml_content
	frappe.response.type = "download"
	frappe.response.display_content_as = "attachment"


@frappe.whitelist()
def create_sales_invoice_additional_fields_doctype_khayam(name: str, doctype: str):
	"""Manually (re)create the ZATCA additional fields for an invoice.

	Same logic as ksa_compliance's on-submit hook, callable on demand.
	"""
	from ksa_compliance import logger
	from ksa_compliance.ksa_compliance.doctype.sales_invoice_additional_fields.sales_invoice_additional_fields import (
		SalesInvoiceAdditionalFields,
	)
	from ksa_compliance.ksa_compliance.doctype.zatca_business_settings.zatca_business_settings import (
		ZATCABusinessSettings,
	)
	from ksa_compliance.ksa_compliance.doctype.zatca_egs.zatca_egs import ZATCAEGS
	from ksa_compliance.ksa_compliance.doctype.zatca_precomputed_invoice.zatca_precomputed_invoice import (
		ZATCAPrecomputedInvoice,
	)
	from ksa_compliance.standard_doctypes import sales_invoice as ksa_si

	frappe.has_permission("Sales Invoice", "submit", name, throw=True)

	sales_invoice_doc = frappe.get_doc("Sales Invoice", name)

	if doctype == "Sales Invoice" and not ksa_si._should_enable_zatca_for_invoice(name):
		logger.info(f"Skipping additional fields for {name} because it's before start date")
		return

	settings = ZATCABusinessSettings.for_invoice(name, doctype)
	if not settings:
		logger.info(f"Skipping additional fields for {name} because of missing ZATCA settings")
		return

	if name in ksa_si.IGNORED_INVOICES:
		logger.info(f"Skipping additional fields for {name} because it's in the ignore list")
		return

	if doctype == "Sales Invoice" and sales_invoice_doc.is_consolidated:
		logger.info(f"Skipping additional fields for {name} because it's consolidated")
		return

	si_additional_fields_doc = SalesInvoiceAdditionalFields.create_for_invoice(name, doctype)
	precomputed_invoice = ZATCAPrecomputedInvoice.for_invoice(name)
	is_live_sync = settings.is_live_sync
	if precomputed_invoice:
		logger.info(f"Using precomputed invoice {precomputed_invoice.name} for {name}")
		si_additional_fields_doc.use_precomputed_invoice(precomputed_invoice)

		egs_settings = ZATCAEGS.for_device(precomputed_invoice.device_id)
		if not egs_settings:
			logger.warning(f"Could not find EGS for device {precomputed_invoice.device_id}")
		else:
			is_live_sync = egs_settings.is_live_sync

	si_additional_fields_doc.insert()
	if is_live_sync:
		frappe.utils.background_jobs.enqueue(
			ksa_si._submit_additional_fields,
			doc=si_additional_fields_doc,
			enqueue_after_commit=True,
		)
