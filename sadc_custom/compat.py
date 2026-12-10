# Copyright (c) 2026, SADC
# License: MIT. See LICENSE
"""Compatibility helpers for ksa_compliance **0.35.x** and **0.63.x**.

Differences that matter to this app:

=================  ===========================================================
0.35.x             signed XML is a ``File`` attachment
                   (``<invoice>-AdditionalFields*.xml``); no ``invoice_xml``
                   field, no ``get_signed_xml()``, no
                   ``ZATCA Return Against Reference`` doctype.
0.63.x             adds ``SalesInvoiceAdditionalFields.invoice_xml`` and
                   ``get_signed_xml()``; the return-reference doctype exists.
=================  ===========================================================

Everything here is feature-detected, never version-string based, so it keeps
working on versions newer than 0.63 as well.
"""

import hashlib

import frappe
from frappe import _

ADDITIONAL_FIELDS = "Sales Invoice Additional Fields"


def ksa_version() -> str:
	"""Best effort version string, for logging only."""
	try:
		return str(frappe.get_attr("ksa_compliance.__version__"))
	except Exception:
		return "unknown"


def has_doctype(doctype: str | None) -> bool:
	return bool(doctype) and bool(frappe.db.exists("DocType", doctype))


def get_additional_fields(docname: str):
	"""Latest Sales Invoice Additional Fields record for an invoice."""
	name = frappe.db.get_value(
		ADDITIONAL_FIELDS, {"sales_invoice": docname, "is_latest": 1}, "name"
	)
	if not name:
		name = frappe.db.get_value(ADDITIONAL_FIELDS, {"sales_invoice": docname}, "name")
	if not name:
		frappe.throw(
			_("No Sales Invoice Additional Fields document found for {0}").format(
				frappe.bold(docname)
			)
		)
	return frappe.get_doc(ADDITIONAL_FIELDS, name)


def _read_xml_files(doc, name_contains: tuple[str, ...] = ()) -> list[tuple[str, str]]:
	found = []
	# DB level query: v16 enforces field level permissions on frappe.get_all/get_list
	# for File.attached_to_name, which breaks print rendering and this helper.
	for attachment in frappe.db.get_all(
		"File",
		filters={"attached_to_doctype": doc.doctype, "attached_to_name": doc.name},
		fields=["name", "file_name"],
	):
		file_name = attachment.get("file_name") or ""
		if not file_name.lower().endswith(".xml"):
			continue
		if name_contains and not any(token in file_name for token in name_contains):
			continue
		try:
			content = frappe.get_doc("File", attachment["name"]).get_content()
		except Exception:
			# A stale File row (file removed from the disk) must not break the
			# whole PDF generation; skip it and use the next source.
			continue
		if isinstance(content, bytes):
			content = content.decode("utf-8", "replace")
		found.append((file_name, content))
	return found


def get_signed_xml(siaf) -> str | None:
	"""Signed XML for a Sales Invoice Additional Fields document.

	0.63+ : ``invoice_xml`` / ``get_signed_xml()``.
	0.35  : ``.xml`` attachment.
	"""
	getter = getattr(siaf, "get_signed_xml", None)
	if callable(getter):
		try:
			xml = getter()
			if xml:
				return xml
		except Exception:
			frappe.log_error(
				title="SADC: get_signed_xml failed",
				message=f"{siaf.doctype} {siaf.name}\n{frappe.get_traceback()}",
			)

	xml = siaf.get("invoice_xml") if hasattr(siaf, "get") else None
	if xml:
		return xml

	files = _read_xml_files(siaf)
	return files[0][1] if files else None


def xml_files_for_invoice(docname: str, doctype: str = "Sales Invoice") -> list[tuple[str, bytes]]:
	"""All XML files that belong to an invoice, whatever the ksa version.

	Returns ``[(file_name, bytes), ...]`` - one entry per unique XML content.
	"""
	files: list[tuple[str, bytes]] = []
	seen: set[str] = set()

	def add(file_name: str, content: str | bytes):
		data = content.encode("utf-8") if isinstance(content, str) else content
		if not data:
			return
		# De-duplicate by content, not by name: the same signed XML can be
		# present both as the Additional Fields value and as an attached file.
		key = hashlib.sha256(data).hexdigest()
		if key in seen:
			return
		seen.add(key)
		files.append((file_name, data))

	try:
		siaf = get_additional_fields(docname)
	except frappe.ValidationError:
		siaf = None

	if siaf:
		xml = get_signed_xml(siaf)
		if xml:
			add(f"{siaf.name}.xml", xml)
		# 0.35 keeps the XML as a File on the Additional Fields document
		for file_name, content in _read_xml_files(siaf):
			add(file_name, content)

	# legacy: XML attached directly to the invoice
	for file_name, content in _read_xml_files(
		frappe._dict(doctype=doctype, name=docname), name_contains=("AdditionalFields",)
	):
		add(file_name, content)

	return files
