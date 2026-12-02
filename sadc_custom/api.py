# Copyright (c) 2026, SADC
# License: MIT. See LICENSE
"""Whitelisted SADC methods.

These used to be patched straight into ERPNext / ksa_compliance source files:

* ``attach_xml_to_pdf``  - was appended to ``erpnext/accounts/doctype/sales_invoice/sales_invoice.py``
* ``download_xml``       - was a rewrite inside ksa_compliance's ``sales_invoice_additional_fields.py``
* ``create_sales_invoice_additional_fields_doctype_khayam`` - was added to
  ``ksa_compliance/standard_doctypes/sales_invoice.py``

They now live here so ERPNext and ksa_compliance can be reverted to stock code.
"""

from io import BytesIO

import frappe
from frappe import _


@frappe.whitelist()
def attach_xml_to_pdf(docname, doctype="Sales Invoice"):
	"""Render the print format to PDF and embed the ZATCA XML attachment(s) in it.

	Needs PyMuPDF (``pip install PyMuPDF``). The result is saved as a private
	``<docname>.pdf`` attached to the document and its ``file_url`` is returned.
	"""
	import fitz  # PyMuPDF
	from frappe.utils.file_manager import save_file
	from frappe.utils.pdf import get_pdf

	frappe.has_permission(doctype, "read", docname, throw=True)

	html = frappe.get_print(doctype, docname)
	pdf_document = fitz.open(stream=get_pdf(html), filetype="pdf")

	attachments = frappe.get_all(
		"File",
		filters={"attached_to_name": docname, "attached_to_doctype": doctype},
		fields=["name", "file_name"],
	)
	if not attachments:
		frappe.throw(_("No attachments found for {0} with name: {1}").format(doctype, docname))

	xml_files = []
	for attachment in attachments:
		file_name = attachment.get("file_name") or ""
		if file_name.startswith(f"{docname}-AdditionalFields") and file_name.endswith(".xml"):
			try:
				# Read the stored file directly (the old patch fetched it over HTTP with the user's sid)
				file_content = frappe.get_doc("File", attachment["name"]).get_content()
				if isinstance(file_content, str):
					file_content = file_content.encode("utf-8")
				xml_files.append((file_name, file_content))
			except Exception as e:
				frappe.throw(_("Error fetching file {0}: {1}").format(file_name, str(e)))

	if not xml_files:
		frappe.throw(_("No XML files found to attach to PDF."))

	for file_name, file_content in xml_files:
		try:
			pdf_document.embfile_add(file_name, file_content)
			frappe.msgprint(_("Successfully embedded XML file: {0}").format(file_name))
		except Exception as e:
			frappe.throw(_("Failed to embed XML file {0}: {1}").format(file_name, str(e)))

	pdf_document.metadata = {
		"Title": "INVOICE-" + docname,
		"Subject": "Embedded XML Invoice",
		"Keywords": "Invoice, PDF/A-3, XML",
		"Producer": "ERPNext",
		"Author": frappe.session.user,
	}
	output_pdf = BytesIO()
	pdf_document.save(output_pdf)
	pdf_document.close()

	file_doc = save_file(f"{docname}.pdf", output_pdf.getvalue(), doctype, docname, is_private=True)
	return {"file_url": file_doc.file_url}


@frappe.whitelist()
def download_xml(id: str):
	"""Download the signed ZATCA XML of a Sales Invoice Additional Fields doc and, if it is not
	there yet, also attach it to the Sales Invoice (``<name>.xml``, private)."""
	frappe.has_permission("Sales Invoice Additional Fields", "read", id, throw=True)

	siaf = frappe.get_doc("Sales Invoice Additional Fields", id)
	xml_content = siaf.get_signed_xml()
	if not xml_content:
		frappe.throw(_("No XML content found to download."))

	file_name = siaf.name + ".xml"
	existing_file = frappe.db.exists(
		"File",
		{
			"file_name": file_name,
			"attached_to_doctype": "Sales Invoice",
			"attached_to_name": siaf.sales_invoice,
		},
	)

	if existing_file:
		frappe.msgprint(_("The XML file '{}' is already attached to the Sales Invoice.").format(file_name))
	else:
		file_doc = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": file_name,
				"attached_to_doctype": "Sales Invoice",
				"attached_to_name": siaf.sales_invoice,
				"is_private": 1,
				"content": xml_content,
			}
		)
		try:
			file_doc.insert()
			frappe.db.commit()
			frappe.msgprint(
				_("The XML file '{}' has been successfully attached to the Sales Invoice.").format(file_name)
			)
		except Exception as e:
			frappe.log_error(message=str(e), title="XML File Attachment Error")
			frappe.throw(_("An error occurred while attaching the XML file: {}").format(str(e)))

	frappe.response.filename = file_name
	frappe.response.filecontent = xml_content
	frappe.response.type = "download"
	frappe.response.display_content_as = "attachment"


@frappe.whitelist()
def create_sales_invoice_additional_fields_doctype_khayam(name, doctype):
	"""Manually (re)create the ZATCA Sales Invoice Additional Fields for an invoice.

	Same logic as ksa_compliance's ``create_sales_invoice_additional_fields_doctype`` on_submit
	hook, but callable on demand (it used to back a commented-out "Send To Zatca" button).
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
			# EGS Setting overrides company-wide setting
			is_live_sync = egs_settings.is_live_sync

	si_additional_fields_doc.insert()
	if is_live_sync:
		frappe.utils.background_jobs.enqueue(
			ksa_si._submit_additional_fields,
			doc=si_additional_fields_doc,
			enqueue_after_commit=True,
		)
