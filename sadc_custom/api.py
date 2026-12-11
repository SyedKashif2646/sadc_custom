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

# ``background-image: url(...)`` in inline CSS.
_CSS_URL_RE = re.compile(r"url\(\s*(['\"]?)([^)'\"]+?)\1\s*\)", re.IGNORECASE)

# 1x1 transparent PNG.  Used instead of a local image that cannot be read so
# that wkhtmltopdf never aborts on a broken/missing file.
_TRANSPARENT_PNG = (
	"data:image/png;base64,"
	"iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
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


def _local_file_path(src: str) -> str | None:
	"""Return the site file path behind ``src``, or ``None``.

	Handles relative URLs, URLs already expanded to this site, and absolute
	URLs that still point to a ``/files`` path.
	"""
	src = (src or "").strip()
	if not src or src.startswith(("data:", "//")):
		return None

	# A template may already have expanded the URL to this site's base URL.
	site_url = frappe.utils.get_url().rstrip("/")
	if src.startswith(site_url + "/"):
		src = src[len(site_url) :]
	elif src.startswith(("http://", "https://")):
		path = urlparse(src).path
		if not path.startswith(("/files/", "/private/files/")):
			return None
		src = path

	path = unquote(urlparse(src).path)
	if not path.startswith(("/files/", "/private/files/")):
		return None
	return path


def _data_uri_for_local_image(src: str) -> str | None:
	"""Return a ``data:`` URI for a site-local image, or ``None``."""
	path = _local_file_path(src)
	if not path:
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

	If a local image cannot be read (for example a stale company logo), it is
	replaced with a transparent pixel instead of being left in the HTML -
	wkhtmltopdf treats a broken image as a fatal error.
	"""

	def replace_img(match):
		prefix, quote, quoted_src, bare_src = match.groups()
		src = quoted_src if quote else bare_src
		if not _local_file_path(src):
			return match.group(0)

		data_uri = _data_uri_for_local_image(src) or _TRANSPARENT_PNG
		if quote:
			return f"{prefix}{quote}{data_uri}{quote}"
		return f"{prefix}{data_uri}"

	def replace_css(match):
		quote, src = match.groups()
		if not _local_file_path(src):
			return match.group(0)
		data_uri = _data_uri_for_local_image(src) or _TRANSPARENT_PNG
		return f'url("{data_uri}")'

	html = _IMG_SRC_RE.sub(replace_img, html)
	return _CSS_URL_RE.sub(replace_css, html)


def _blank_remote_images(html: str) -> str:
	"""Last-resort cleanup: keep data URIs, blank every other image.

	Used only if wkhtmltopdf still reports a broken image after local images
	have been embedded (for example an image hosted on an unreachable domain).
	"""

	def replace_img(match):
		prefix, quote, quoted_src, bare_src = match.groups()
		src = quoted_src if quote else bare_src
		if src.startswith("data:"):
			return match.group(0)
		if quote:
			return f"{prefix}{quote}{_TRANSPARENT_PNG}{quote}"
		return f"{prefix}{_TRANSPARENT_PNG}"

	def replace_css(match):
		quote, src = match.groups()
		if src.startswith("data:"):
			return match.group(0)
		return "none"

	return _CSS_URL_RE.sub(replace_css, _IMG_SRC_RE.sub(replace_img, html))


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


def _ensure_qr_attached(doctype: str, docname: str, qr: str | None = None) -> bool:
	"""Make sure the invoice QR image is available in the attachments list.

	Returns ``True`` when a new file was attached.
	"""
	if not docname:
		return False

	attached = frappe.db.get_all(
		"File",
		filters={"attached_to_doctype": doctype, "attached_to_name": docname},
		fields=["file_name"],
	)
	if any(
		(row.get("file_name") or "").lower().endswith(_IMAGE_EXTENSIONS) for row in attached
	):
		return False

	qr = qr or _qr_image(doctype, docname)
	if not qr:
		return False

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
			return False

		from frappe.utils.file_manager import save_file

		save_file(f"{docname}-QRCode.png", content, doctype, docname, is_private=False)
		return True
	except Exception:
		frappe.log_error(
			title="SADC: QR attachment failed",
			message=f"{doctype} {docname}\n{frappe.get_traceback()}",
		)
		return False


def _notify_qr_attached(doctype: str, docname: str) -> None:
	"""Tell any open form to reload, so the new QR attachment is visible."""
	try:
		frappe.publish_realtime(
			"sadc_qr_attached",
			{"doctype": doctype, "name": docname},
			doctype=doctype,
			docname=docname,
			after_commit=True,
		)
	except Exception:
		# Realtime is optional (socketio may be disabled); the file is attached
		# either way and appears on the next reload.
		pass


def attach_qr_on_invoice_submit(doc, method=None):
	"""Attach an already available QR image when the invoice is submitted.

	Usually the QR only exists after ZATCA responds, in which case
	:func:`attach_qr_to_invoice` (Additional Fields ``on_update``) attaches it.
	This hook covers pre-computed invoices where the QR is ready up front.
	"""
	if _ensure_qr_attached(doc.doctype, doc.name):
		_notify_qr_attached(doc.doctype, doc.name)


def attach_qr_to_invoice(doc, method=None):
	"""Attach the QR image to the invoice as soon as ksa generates it.

	Registered as ``Sales Invoice Additional Fields -> on_update``.  The field
	only fires once the ZATCA response (and therefore ``qr_code``) is available,
	both for synchronous and background/queued e-invoice generation.
	"""
	if not doc.get("qr_code"):
		return

	invoice = doc.get("sales_invoice")
	if not invoice:
		return

	doctype = doc.get("invoice_doctype") or "Sales Invoice"
	try:
		qr = getattr(doc, "qr_image_src", None)
	except Exception:
		qr = None

	if _ensure_qr_attached(doctype, invoice, qr=qr):
		_notify_qr_attached(doctype, invoice)


def _attach_xml_files(doctype: str, docname: str, files: list[tuple[str, bytes]]) -> None:
	"""Attach the signed XML files next to the generated PDF.

	They are attached together with the PDF (the "Attach XML To PDF" action),
	never on submit, and only once per file name.
	"""
	if not docname or not files:
		return

	from frappe.utils.file_manager import get_content_hash, save_file

	existing_hashes = {
		row.get("content_hash")
		for row in frappe.db.get_all(
			"File",
			filters={"attached_to_doctype": doctype, "attached_to_name": docname},
			fields=["content_hash"],
		)
		if row.get("content_hash")
	}

	for file_name, content in files:
		content_hash = get_content_hash(content)
		if content_hash in existing_hashes:
			continue
		try:
			save_file(file_name, content, doctype, docname, is_private=True)
			existing_hashes.add(content_hash)
		except Exception:
			frappe.log_error(
				title="SADC: XML attachment failed",
				message=f"{doctype} {docname} {file_name}\n{frappe.get_traceback()}",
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
	}
	try:
		pdf_bytes = _embed_xml_in_pdf(
			frappe.utils.pdf.get_pdf(html, options=pdf_options), xml_files
		)
	except frappe.ValidationError as exc:
		if "broken image" not in str(exc).lower():
			raise
		# wkhtmltopdf still found an unreachable image (for example an external
		# logo).  Generate the PDF without non-data images rather than failing.
		frappe.logger("sadc_custom").warning(
			"SADC: retrying PDF generation without remote images for %s %s",
			doctype,
			docname,
		)
		pdf_bytes = _embed_xml_in_pdf(
			frappe.utils.pdf.get_pdf(_blank_remote_images(html), options=pdf_options),
			xml_files,
		)

	from frappe.utils.file_manager import save_file

	file_doc = save_file(f"{docname}.pdf", pdf_bytes, doctype, docname, is_private=True)

	# Attach the Additional Fields (signed XML) together with the PDF.  The XML
	# is still embedded inside the PDF as well.
	_attach_xml_files(doctype, docname, xml_files)

	return {"file_url": file_doc.file_url}


@frappe.whitelist()
def download_xml(id: str):
	"""Download the ZATCA XML of a Sales Invoice Additional Fields document.

	The XML is only streamed to the browser here.  It is attached to the
	invoice together with the PDF by the "Attach XML To PDF" action.
	"""
	frappe.has_permission(ADDITIONAL_FIELDS, "read", id, throw=True)

	siaf = frappe.get_doc(ADDITIONAL_FIELDS, id)
	xml_content = get_signed_xml(siaf)
	if not xml_content:
		frappe.throw(_("No XML content found to download."))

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
