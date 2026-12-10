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

import base64
import mimetypes
import re
from io import BytesIO
from urllib.parse import unquote, urlparse

import frappe
from frappe import _

from sadc_custom.compat import (
	ADDITIONAL_FIELDS,
	get_additional_fields,
	get_signed_xml,
	xml_files_for_invoice,
)

# ``<img src="...">`` (quoted or unquoted) - used to embed local images in the PDF.
_IMG_SRC_RE = re.compile(
	r"(<img\b[^>]*?\bsrc\s*=\s*)(?:([\"'])(.*?)\2|([^\s\"'>]+))",
	re.IGNORECASE | re.DOTALL,
)

# Image extensions that count as an attached invoice QR code.
_IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg")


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


def _data_uri_for_local_image(src: str) -> str | None:
	"""Return a ``data:`` URI for a site-local image, or ``None``.

	Only ``/files`` and ``/private/files`` URLs are handled.  Remote URLs and
	images that are already data URIs are left untouched.
	"""
	src = (src or "").strip()
	if not src or src.startswith(("data:", "http://", "https://", "//")):
		return None

	# A template may already have expanded the URL to this site's base URL.
	site_url = frappe.utils.get_url().rstrip("/")
	if src.startswith(site_url + "/"):
		src = src[len(site_url) :]

	path = unquote(urlparse(src).path)
	if not path.startswith(("/files/", "/private/files/")):
		return None

	try:
		from frappe.utils.file_manager import get_file

		_file_name, content = get_file(path)
	except Exception:
		return None

	if not content:
		return None
	if isinstance(content, str):
		content = content.encode("utf-8")

	mime_type = mimetypes.guess_type(path)[0] or "application/octet-stream"
	return f"data:{mime_type};base64,{base64.b64encode(content).decode()}"


def _inline_local_images(html: str) -> str:
	"""Embed site-local images as data URIs before generating the PDF.

	Newer Frappe versions disable local file access in wkhtmltopdf, and public
	file URLs containing spaces (for example the company logo) cannot always be
	resolved.  Embedding the bytes avoids both the network and the file system,
	so the same code works on v14, v15 and v16.
	"""

	def replace(match):
		prefix, quote, quoted_src, bare_src = match.groups()
		src = quoted_src if quote else bare_src
		data_uri = _data_uri_for_local_image(src)
		if not data_uri:
			return match.group(0)
		if quote:
			return f"{prefix}{quote}{data_uri}{quote}"
		return f"{prefix}{data_uri}"

	return _IMG_SRC_RE.sub(replace, html)


def _qr_image(doctype: str, docname: str) -> str | None:
	"""QR code of an invoice as a data URI or file URL, whatever the ksa version."""
	try:
		siaf = get_additional_fields(docname)
	except frappe.ValidationError:
		siaf = None

	if siaf:
		try:
			qr = getattr(siaf, "qr_image_src", None)
		except Exception:
			qr = None
		if qr:
			return qr

	# ksa_compliance 0.35 sometimes stores the image directly on the invoice.
	try:
		return frappe.db.get_value(doctype, docname, "ksa_einv_qr") or None
	except Exception:
		return None


def _ensure_qr_attached(doctype: str, docname: str) -> None:
	"""Make sure the invoice QR image is available in the attachments list."""
	attached = frappe.db.get_all(
		"File",
		filters={"attached_to_doctype": doctype, "attached_to_name": docname},
		fields=["file_name"],
	)
	if any(
		(row.get("file_name") or "").lower().endswith(_IMAGE_EXTENSIONS) for row in attached
	):
		return

	qr = _qr_image(doctype, docname)
	if not qr:
		return

	try:
		if qr.startswith("data:"):
			_, encoded = qr.split(",", 1)
			content = base64.b64decode(encoded)
		else:
			from frappe.utils.file_manager import get_file

			_file_name, content = get_file(qr)
			if isinstance(content, str):
				content = content.encode("utf-8")

		if not content:
			return

		from frappe.utils.file_manager import save_file

		save_file(f"{docname}-QRCode.png", content, doctype, docname, is_private=False)
	except Exception:
		frappe.log_error(
			title="SADC: QR attachment failed",
			message=f"{doctype} {docname}\n{frappe.get_traceback()}",
		)


def _remove_invoice_xml_attachments(doctype: str, docname: str, siaf=None) -> None:
	"""Remove XML copies that the old "Prepare XML" button attached to invoices.

	The signed XML now lives on the Sales Invoice Additional Fields document
	(``invoice_xml``), so a second copy on the invoice only clutters the
	attachments list.  The file is kept when it is the only source of the XML.
	"""
	if not docname:
		return

	if siaf is None:
		try:
			siaf = get_additional_fields(docname)
		except frappe.ValidationError:
			return

	if not siaf.get("invoice_xml"):
		return

	for attachment in frappe.db.get_all(
		"File",
		filters={"attached_to_doctype": doctype, "attached_to_name": docname},
		fields=["name", "file_name"],
	):
		file_name = (attachment.get("file_name") or "").lower()
		if not file_name.endswith(".xml") or "additionalfields" not in file_name:
			continue
		try:
			frappe.delete_doc("File", attachment["name"], ignore_permissions=True, force=True)
		except Exception:
			frappe.log_error(
				title="SADC: XML attachment cleanup failed",
				message=f"{doctype} {docname}\n{frappe.get_traceback()}",
			)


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

	# Keep the QR image in the attachments list (the print format can also use
	# it as a fallback on ksa versions without ``qr_image_src``).
	_ensure_qr_attached(doctype, docname)

	html = _inline_local_images(frappe.get_print(doctype, docname))
	pdf_options = {
		# A missing/blocked logo must not abort the whole PDF; the QR code is
		# embedded as a data URI and is always available.
		"load-error-handling": "ignore",
		"load-media-error-handling": "ignore",
	}
	pdf_bytes = _embed_xml_in_pdf(
		frappe.utils.pdf.get_pdf(html, options=pdf_options), xml_files
	)

	# The XML is embedded in the PDF only - it is not attached as a separate
	# file any more.  Drop the copy the old "Prepare XML" button created.
	_remove_invoice_xml_attachments(doctype, docname)

	from frappe.utils.file_manager import save_file

	file_doc = save_file(f"{docname}.pdf", pdf_bytes, doctype, docname, is_private=True)
	return {"file_url": file_doc.file_url}


@frappe.whitelist()
def download_xml(id: str):
	"""Download the ZATCA XML of a Sales Invoice Additional Fields document.

	The XML is only streamed to the browser.  It is no longer attached to the
	invoice, so the attachments list stays limited to the PDF and the QR code.
	"""
	frappe.has_permission(ADDITIONAL_FIELDS, "read", id, throw=True)

	siaf = frappe.get_doc(ADDITIONAL_FIELDS, id)
	xml_content = get_signed_xml(siaf)
	if not xml_content:
		frappe.throw(_("No XML content found to download."))

	# Clean up copies created by older versions of this button.
	invoice_doctype = siaf.get("invoice_doctype") or "Sales Invoice"
	_remove_invoice_xml_attachments(invoice_doctype, siaf.get("sales_invoice"), siaf)

	frappe.response.filename = f"{siaf.name}.xml"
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
