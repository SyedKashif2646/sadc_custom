# SADC Customisation Inventory

Read-only audit of `https://sadc.metadaftr.com` taken before this app was created.
Everything listed here is now owned by the `sadc_custom` app (module **SADC Custom**),
unless marked as *other app*.

- Site: `sadc.metadaftr.com`
- Country / currency: Saudi Arabia / SAR, timezone `Asia/Riyadh`
- Companies: `Saudi Arabian Development Co. Ltd` (SADCL), `Saudi Arabian Development Co. Ltd.` (SADCLB)
- Fiscal years: 2024, 2025, 2026
- Data volume: 220 Customers, 1,187 Items, 1,154 Sales Invoices, 138 Sales Orders,
  3,241 GL Entries, 10 Warehouses, 10 Users. No suppliers, purchase documents,
  employees or stock ledger entries are in use.

## Installed apps

| App | Version | Branch | Note |
|---|---|---|---|
| frappe | 14.81.3 | version-14 | |
| erpnext | 14.74.0 | version-14 | |
| hrms | 16.0.0-dev | **develop** | v16 on ERPNext v14 — unsupported, must be fixed |
| ksa_compliance | 0.35.0 | master | ZATCA e-invoicing |
| bajrai_customizations | 0.0.1 | master | hooks/fixtures only, no Doctypes — being retired |
| ecommerce_integrations | — | — | **not installed**, but its patch ran and `Unicommerce Shipment Manifest` is left behind |

## Custom fields (14 shipped in v1.0, 22 from v1.1; see last section)

| DocType | Field | Type | Note |
|---|---|---|---|
| Sales Invoice | `sadc_ref_no` | Data | was a direct core DocType edit → now a Custom Field |
| Sales Invoice | `bank_term` | Link → Bank Details | hidden, default `Bank Details For Print Format`; was core |
| Sales Invoice | `bank_details` | Text Editor | hidden; was core |
| Sales Invoice | `custom_return_reason` | Data | |
| Sales Invoice | `custom_section_break_becvo` | Section Break | |
| Sales Invoice | `workflow_state` | Link → Workflow State | required by the workflow |
| Sales Order | `sadc_ref_no` | Data | was core |
| Sales Order | `skip_delivery_note` | Check | hidden + print hidden; was core |
| Sales Order | `workflow_state` | Link → Workflow State | required by the workflow |
| Delivery Note | `custom_dimensions_section` | Section Break | was core |
| Contact | `is_billing_contact` | Check | |
| Print Settings | `compact_item_print` | Check | required by the SADC print format |
| Print Settings | `print_taxes_with_zero_amount` | Check | |
| Print Settings | `print_uom_after_quantity` | Check | |

Fields owned by other apps are deliberately left with those apps: ZATCA/KSA fields
(`company_trn`, `ksa_einv_qr`, Arabic names, `is_zero_rated`, `is_exempt`,
`custom_zatca_*`, VAT/TIN/Additional Buyer IDs) and HRMS fields on Employee,
Department, Designation and Company.

## Property setters (152 shipped)

154 existed on the site; 2 were dropped because they belong to dead/unrelated
doctypes (`Unicommerce Shipment Manifest`, `Sales Invoice Additional Fields`).

| DocType | Count |
|---|---:|
| Sales Invoice | 29 |
| Sales Order | 23 |
| Delivery Note | 10 |
| Purchase Invoice | 10 |
| Purchase Order | 10 |
| Purchase Receipt | 9 |
| Quotation | 8 |
| Supplier Quotation | 7 |
| Item | 5 |
| Lead | 5 |
| Sales Invoice Item | 5 |
| Customer | 4 |
| Employee | 4 |
| Delivery Note Item | 2 |
| Purchase Receipt Item | 2 |
| Salary Slip | 2 |
| Supplier | 2 |
| 16 more DocTypes | 1 each |

By property: `hidden` 62, `print_hide` 36, `in_list_view` 20, `default` 10,
`field_order` 7, `reqd` 6, `options` 3, `mandatory_depends_on` 2,
`ignore_user_permissions` 2, `default_print_format` 2, `read_only` 1,
`ignore_xss_filter` 1.

Main themes:

1. **Rounding removed** — `rounded_total` / `base_rounded_total` hidden and not
   printed, `disable_rounded_total = 1` on Sales Invoice, Sales Order,
   Delivery Note, Purchase Invoice/Order/Receipt, Quotation, Supplier Quotation.
2. **Form layout** — `field_order` rewritten on Sales Invoice, Sales Order,
   Sales Invoice Item, Customer, Item Tax Template, Mode of Payment, Tax Category.
3. **Printing** — `default_print_format` = `SADC Sales Invoice` (Sales Invoice),
   `SADC Proforma Invoice` (Sales Order); `tax_id` and `in_words` visible in print;
   `payment_schedule` hidden in print.
4. **Naming series** — Customer/Item/Supplier series hidden, Employee series
   required, Sales Order default `SAL-ORD-.YYYY.-`, and Sales Invoice
   `naming_series` set to `.` (verify this is intended).
5. **List views** — Lead columns, `per_billed` / `per_delivered` on Sales Order,
   `grand_total`, `zatca`, `zatca_integration` on Sales Invoice.
6. Sales Invoice `items` ignores user permissions and XSS filter.
7. `Packed Item.rate` read-only, `scan_barcode` visible on stock documents.

## Workflows

| Workflow | DocType | Active |
|---|---|---|
| Proforma Invoice New WorkFlow | Sales Order | yes |
| Sales Invoice Workflow | Sales Invoice | yes |
| Proforma Workflow | Sales Order | no (kept as-is) |

Both active workflows use the same states: `Draft → Pending → Reviewed/Approved/Rejected`,
with `Cancelled` available. Transitions: `Send for Approval` (Proforma Invoice
Creator), `Review` / `Approve` / `Reject` (Administrator, Financial Manager).
`Approved` submits the document (`doc_status = 1`).

Role `Proforma Invoice Creator` is created by the app, together with 25
`Custom DocPerm` rows (read on masters, create/write on Sales Order and Sales
Invoice, no submit, create/submit on Sales Invoice Additional Fields).

## Notifications (11)

| Notification | DocType | Event | Enabled |
|---|---|---|---|
| Proforma Email Notification | Sales Order | New | yes |
| Proforma System Notification | Sales Order | Save | no |
| Proforma Email Notficaiton | Sales Order | Save | no |
| Sales Invoice Notification | Sales Invoice | Save | yes |
| Sales Invoice Email Notification | Sales Invoice | Save | no |
| Notification for new fiscal year | Fiscal Year | New | yes |
| Material Request Receipt Notification | Material Request | Value Change | yes |
| Exit Interview Scheduled | Exit Interview | Days Before | yes |
| Retention Bonus | Retention Bonus | Days Before | yes |
| Training Feedback | Training Result | Submit | yes |
| Training Scheduled | Training Event | Submit | yes |

The three disabled ones are shipped disabled, exactly as they are on the site.

## Print formats (4)

| Print Format | DocType | Standard | Default | Note |
|---|---|---|---|---|
| SADC Sales Invoice | Sales Invoice | No | yes | set via property setter |
| SADC Sales Invoice (OLD QR) | Sales Invoice | No | no | kept for old invoices |
| SADC Proforma Invoice | Sales Order | No | yes | was `standard = Yes` on the site; shipped as `No` so it stays editable |
| sadc sale invoice print | Sales Invoice | No | no | disabled, kept for reference |

KSA Compliance's ZATCA Phase 1/2 and ERPNext's regional formats stay with their
own apps.

## Client script (1)

`Custom Zatca Status` on the Sales Invoice **list view**:

- fetches `integration_status` from `Sales Invoice Additional Fields`,
- injects a colour-coded "Zatca Status" pill into every row,
- statuses: Accepted (green), Accepted with warnings (blue), Resend (yellow),
  Rejected (red), Clearance switched off (orange), Ready For Batch / Corrected (grey).

Performance note: it requests `limit_page_length: 100000` on every list refresh.
With 1,154 invoices this is acceptable; above ~20k it should be moved to a
server-side listview field.

## Form script (`doctype_js`)

`public/js/sales_invoice.js` — exact copy of the script from
`bajrai_customizations`, loaded with
`doctype_js = {"Sales Invoice": "public/js/sales_invoice.js"}`.

Adds two buttons on the Sales Invoice form in the **Embedded PDF** group:

| Button | Does |
|---|---|
| Prepare XML | `frappe.db.get_value` on `Sales Invoice Additional Fields` by `sales_invoice`, then opens `ksa_compliance...sales_invoice_additional_fields.download_xml?id=<doc>` |
| Attach XML To PDF | `frappe.call` to `erpnext.accounts.doctype.sales_invoice.sales_invoice.attach_xml_to_pdf` |

`attach_xml_to_pdf` is **not** in stock ERPNext 14 — it is currently a core patch
on the server (`apps/erpnext/erpnext/accounts/doctype/sales_invoice/sales_invoice.py`).
It must be ported into the app or the button will break when core patches are
reverted. The rest of the script only depends on `ksa_compliance`.

## Anomalies found during the audit

1. **Direct ERPNext core DocType edits** — `Sales Invoice`, `Sales Order` and
   `Delivery Note` JSON contained SADC fields. These are now Custom Fields; the
   core files must be reverted during migration (see runbook).
2. **HRMS 16.0.0-dev on ERPNext 14** — unsupported combination, a likely source
   of hidden core patches.
3. `ecommerce_integrations` patch ran in 2024 but the app is not installed;
   `Unicommerce Shipment Manifest` and a property setter on it are leftovers.
4. `Customer` form field order references `custom_b2c`, a field that does not
   exist (stale customisation). Shipped as-is; clean up when convenient.
5. `Sales Invoice.naming_series` default and options are `.` — confirm the
   invoice numbering is what finance expects.
6. Error Log has repeated `Workflow Approve threw an error` entries for Sales
   Invoice `024220`, `024221`, `024222` in January 2026 (frappe
   `model/workflow.py` bulk action). Re-test after migration.


---

# Core / ksa edits ported in v1.1

Found by diffing the server's `apps/` folder against the original releases
(frappe v14.81.3, erpnext v14.74.0, ksa_compliance 0.35.0). Exact diffs are in
`docs/reference_diffs/`.

## New Custom Fields (+8, total 22)

| DocType | Field | Type | Note |
|---|---|---|---|
| Company | `company_cr` | Data | Company commercial registration |
| Sales Invoice | `company_cr` | Data | fetched from `company.company_cr` |
| Sales Invoice | `customer_reference` | Data | standard filter |
| Sales Invoice | `delivery_date` | Date | |
| Sales Invoice | `bank_account` | Data | |
| Sales Invoice | `s_c_b` | Section Break | holds `bank_term` / `bank_details` |
| Sales Order | `company_cr` | Data | fetched from `company.company_cr` |
| Sales Order | `customer_reference` | Data | |

`sadc_ref_no` (already shipped) is positioned after `company_cr`, so `company_cr` is a real dependency.

## New DocType

`Bank Details` (module SADC Custom, autoname by `title`, fields `title`, `disabled`, `bank_details`).
It used to live in `erpnext/setup/doctype/bank_details/`. `Sales Invoice.bank_term` links to it.

## New property setters (+2, total 154)

`Sales Taxes and Charges.description`: `hidden = 0`, `read_only = 0` (stock ERPNext hides it and makes it read-only).
Verify: if this was only version drift and not intentional, delete these two setters.

## Python code moved to `sadc_custom/api.py`

| Method | Was | Notes |
|---|---|---|
| `sadc_custom.api.attach_xml_to_pdf` | appended to erpnext `sales_invoice.py` | needs `PyMuPDF`; now reads the XML file directly instead of an HTTP call with the user's `sid`; read-permission check added |
| `sadc_custom.api.download_xml` | rewrite inside ksa `sales_invoice_additional_fields.py` | debug `msgprint`s ("Starting...", "completed") dropped; permission check added |
| `sadc_custom.api.create_sales_invoice_additional_fields_doctype_khayam` | added to ksa `standard_doctypes/sales_invoice.py` | on-demand ZATCA additional-fields creation; no button uses it |

`public/js/sales_invoice.js` now calls the two `sadc_custom.api.*` methods.

## Class overrides (`override_doctype_class`)

| DocType | Class | Replaces |
|---|---|---|
| Sales Order | `sadc_custom.overrides.sales_order.SADCSalesOrder` | `# self.validate_delivery_date()` commented in `validate` (still runs in `before_update_after_submit`) |
| Notification | `sadc_custom.overrides.notification.SADCNotification` | `load_standard_properties` call commented in frappe `notification.py` |

## ksa_compliance run-time patches (`sadc_custom/runtime_patches.py`)

Applied on the first web request / background job of every process.

1. `prevent_cancellation_of_sales_invoice` made a no-op (ksa `before_cancel` hooks were commented out), so Sales Invoices can be cancelled.
2. `Einvoice.get_e_invoice_details` also fills `invoice.billing_references` (list) for returns / debit notes.
3. `e_invoice.xml` is served from `sadc_custom/templates/ksa/e_invoice.xml` (billing reference loop, 2-decimal tax amounts, line-level VAT/amount calculation).

## Home workspace

`sadc_custom/setup_workspace.py` (run on `after_install` and `after_migrate`) adds the "Proforma Invoice"
shortcut (Sales Order list) and the SADC layout to the Home workspace.

## Not ported, on purpose

- Commented-out code in erpnext `sales_invoice.js` (old Prepare XML / Send To Zatca buttons).
- Empty file `erpnext/accounts/doctype/sales_invoice/zatca.py`.
- `repost_required` in Sales Invoice `field_order`/default, `states: []` in Maintenance Schedule Item and the reformatted
  Production Plan Sales Order JSON: these look like ERPNext version drift, not SADC changes.
- Core copy of the `SADC Proforma Invoice` print format (`erpnext/selling/print_format/sadc_proforma_invoice/`): already shipped as a fixture.
- HRMS: no edits found (all files carry the original date; no matching upstream tag to diff against).
