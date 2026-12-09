# SADC Customisation Inventory

State of the `sadc_custom` app **v1.3.0**, built from the local site
`http://172.28.89.82:8001` and cross-checked against live `https://sadc.metadaftr.com`.

## Apps

| App | LIVE | LOCAL (source of this app) |
|---|---|---|
| frappe | 14.81.3 (version-14) | 14.81.3 (HEAD) |
| erpnext | 14.74.0 (version-14) | 14.74.0 (HEAD) |
| hrms | 16.0.0-dev (develop) | **14.38.2 (version-14)** — fixed |
| ksa_compliance | 0.35.0 (master) | 0.63.1 (master) |
| bajrai_customizations | 0.0.1 | **not installed** |
| sadc_custom | not installed | **1.1.1** |

## Ownership rule

```text
Custom Field.is_system_generated = 0  ->  shipped by sadc_custom
Custom Field.is_system_generated = 1  ->  created by ksa_compliance / hrms
```

The site has 136 custom fields: **59 site owned** (declared in
`sadc_custom/custom_fields.py`) and **77 app generated** (left with the owning app).

## Custom fields (59)

Declared in [`sadc_custom/custom_fields.py`](../sadc_custom/custom_fields.py) and
created / updated by `make_custom_fields()` on `after_install` and `after_migrate`.
This is **not** a fixture: a single field whose `options` doctype is missing used to
make Frappe skip the whole `custom_field.json`. Fields are version gated — a field
whose `options` doctype is absent (e.g. `ZATCA Return Against Reference` on
ksa_compliance 0.35) is skipped automatically.

Field flags are matched to the original core `DocField`s - e.g. `Sales Invoice.sadc_ref_no` and `Sales Invoice.customer_reference` keep `in_standard_filter = 1`, so the list view sidebar filter still works.

| DocType | Count | Fields |
|---|---:|---|
| Sales Invoice | 13 | `workflow_state`, `customer_reference`, `company_cr`, `sadc_ref_no`, `delivery_date`, `custom_return_against_additional_references`, `custom_return_reason`, `bank_account`, `custom_zatca_discount_reason`, `custom_section_break_becvo`, `s_c_b`, `bank_term`, `bank_details` |
| Branch | 12 | `custom_zatca_branch_configuration`, `custom_company`, `custom_column_break_gmyw1`, `custom_company_address`, `custom_street`, `custom_additional_street`, `custom_building_number`, `custom_city`, `custom_postal_code`, `custom_district`, `custom_section_break_yzl02`, `custom_branch_ids` |
| Sales Invoice Item | 5 | `custom_zatca_discount_reason`, `custom_zatca_item_tax_category`, `tax_rate`, `tax_amount`, `total_amount` |
| Address | 4 | `custom_building_number`, `custom_area`, `tax_category`, `is_your_company_address` |
| Customer | 4 | `custom_section_break_nxdgf`, `custom_vat_registration_number`, `custom_additional_ids`, `custom_tin` |
| Sales Order | 4 | `workflow_state`, `customer_reference`, `company_cr`, `sadc_ref_no` |
| Payment Entry | 3 | `custom_prepayment_invoice`, `custom_prepayment_invoice_description`, `custom_posting_time` |
| POS Invoice Item | 3 | `tax_rate`, `tax_amount`, `total_amount` |
| Tax Category | 3 | `custom_column_break_680fq`, `custom_zatca_category`, `custom_category_reason` |
| Item Tax Template | 2 | `custom_zatca_item_tax_category`, `custom_category_reason` |
| Company | 1 | `company_cr` |
| Contact | 1 | `is_billing_contact` |
| Mode of Payment | 1 | `custom_zatca_payment_means_code` |
| Print Settings | 3 | `compact_item_print`, `print_taxes_with_zero_amount`, `print_uom_after_quantity` |

Notes:

- The 3 `Print Settings` toggles were created by **ksa_compliance 0.35** on live and
  are not created by 0.63 anymore. They are shipped here so a migrated / rebuilt
  site keeps the same print options. Harmless if KSA starts creating them again —
  the fixture updates the same records.

- `Sales Invoice.custom_return_reason` label is **Return/Debit Reason** (KSA renamed
  it in 0.4x; live still shows "Return Reason").
- `Sales Invoice.s_c_b` is a Section Break whose stored label is literally `null`.
  Kept as-is so the app matches the database.
- `Branch.custom_branch_ids` is a Table of KSA `Additional Seller IDs`;
  `Customer.custom_additional_ids` uses `Additional Buyer IDs`;
  `Sales Invoice.custom_return_against_additional_references` uses
  `ZATCA Return Against Reference`.
- `workflow_state` on Sales Invoice / Sales Order is created by the workflow.
- `Sales Invoice.company_cr` and `Sales Order.company_cr` carry
  `fetch_from = company.company_cr`; `Sales Invoice.bank_details` carries
  `fetch_from = bank_term.bank_details` (these were `fetch_from` rules on the
  original core DocFields; without them the fields do not fill automatically).

## Property setters (160)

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
| Branch | 2 |
| Delivery Note Item | 2 |
| Payment Entry | 2 |
| Purchase Receipt Item | 2 |
| Salary Slip | 2 |
| Sales Taxes and Charges | 4 |
| Supplier | 2 |
| 14 more DocTypes | 1 each |

By property: `hidden` 64, `print_hide` 36, `in_list_view` 20, `default` 10,
`field_order` 9, `reqd` 6, `options` 3, `mandatory_depends_on` 3,
`ignore_user_permissions` 2, `read_only` 3, `default_print_format` 2,
`ignore_xss_filter` 1, `unique` 1.

Main themes:

1. **Rounding removed** — `rounded_total` / `base_rounded_total` hidden and not
   printed, `disable_rounded_total = 1` on Sales Invoice, Sales Order,
   Delivery Note, Purchase Invoice/Order/Receipt, Quotation, Supplier Quotation.
2. **Form layout** — `field_order` on Sales Invoice, Sales Order, Sales Invoice
   Item, Customer, Item Tax Template, Mode of Payment, Tax Category, Branch,
   Payment Entry.
3. **Printing** — `default_print_format` = `SADC Sales Invoice` (Sales Invoice),
   `SADC Proforma Invoice` (Sales Order); `tax_id` / `in_words` visible in print;
   `payment_schedule` hidden.
4. **Naming series** — Customer/Item/Supplier series hidden, Employee series
   required, Sales Order default `SAL-ORD-.YYYY.-`, Sales Invoice `naming_series`
   is `.` (verify with finance).
5. **List views** — Lead columns, `per_billed` / `per_delivered` on Sales Order,
   `grand_total`, `zatca`, `zatca_integration` on Sales Invoice.
6. Sales Invoice `items` ignores user permissions and XSS filter.
7. Branch `branch` unique; Packed Item `rate` read-only.
8. **`Sales Taxes and Charges.item_wise_tax_detail`** — stock ERPNext v14.74.0
   ships this field as `hidden = 1, read_only = 1`; the live site had it patched
   in the core JSON to `0 / 0`. Since core must stay stock, the app now ships the
   two property setters (`hidden = 0`, `read_only = 0`) instead.

## Workflows

| Workflow | DocType | Active |
|---|---|---|
| Proforma Invoice New WorkFlow | Sales Order | yes |
| Sales Invoice Workflow | Sales Invoice | yes |
| Proforma Workflow | Sales Order | no (kept as-is) |

Flow: `Draft → Pending → Reviewed / Approved / Rejected`, `Cancelled` available.
Transitions: `Send for Approval` (Proforma Invoice Creator), `Review` / `Approve` /
`Reject` (Administrator, Financial Manager). `Approved` submits (`doc_status = 1`).

Role `Proforma Invoice Creator` is created by the app with 25 `Custom DocPerm` rows
(read on masters, create/write on Sales Order and Sales Invoice, no submit,
create/submit on Sales Invoice Additional Fields).

## Notifications

The site has 11 notifications. **6 are shipped by ERPNext / HRMS themselves** and are
not part of this app. The app ships the **5 site level** ones:

| Notification | DocType | Event | Module | Standard | Enabled |
|---|---|---|---|---|---|
| Proforma Email Notification | Sales Order | New | Accounts | no | yes |
| Proforma Email Notficaiton | Sales Order | Save | SADC Custom | no | no |
| Proforma System Notification | Sales Order | Save | SADC Custom | no | no |
| Sales Invoice Notification | Sales Invoice | Save | Accounts | no | yes |
| Sales Invoice Email Notification | Sales Invoice | Save | SADC Custom | no | no |

Kept with their own apps (not in fixtures):

| Notification | App / Module |
|---|---|
| Notification for new fiscal year | ERPNext / Accounts |
| Material Request Receipt Notification | ERPNext / Manufacturing |
| Exit Interview Scheduled | HRMS / HR |
| Retention Bonus | HRMS / Payroll |
| Training Feedback | HRMS / HR |
| Training Scheduled | HRMS / HR |

**Why the module matters.** Frappe's `Notification.onload` calls
`get_doc_module(module, doctype, name)` for `is_standard = 1` records and imports
`<app>.<module>.notification.<name>.<name>`. While the fixtures set the module to
`SADC Custom`, that import failed with::

    ModuleNotFoundError: No module named 'sadc_custom.sadc_custom.notification'

and the notification form could not be opened. The app now keeps the original
modules and no longer ships the six app owned notifications.

`Proforma Email Notification` and `Sales Invoice Notification` have **no template
module** anywhere (they are site level records with module `Accounts`), so they
carry `is_standard = 0` — otherwise the same import fails. This is repaired on
existing sites by `patches/v1_1/fix_notification_modules.py`.

## Print formats (4)

| Print Format | DocType | Standard | Default |
|---|---|---|---|
| SADC Sales Invoice | Sales Invoice | No | yes |
| SADC Sales Invoice (OLD QR) | Sales Invoice | No | no |
| SADC Proforma Invoice | Sales Order | No | yes |
| sadc sale invoice print | Sales Invoice | No | no (disabled) |

KSA's ZATCA Phase 1/2 formats and ERPNext's regional formats stay with their apps.

## Client script (1)

`Custom Zatca Status` on the Sales Invoice **list view**: reads `integration_status`
from `Sales Invoice Additional Fields`, injects a colour coded "Zatca Status" pill
(Accepted green, Accepted with warnings blue, Resend yellow, Rejected red,
Clearance switched off orange, Ready For Batch / Corrected grey).

Performance: it requests `limit_page_length: 100000` on every list refresh. Fine at
1,154 invoices; above ~20k it should become a server side listview field.

## Form script + server API

`doctype_js = {"Sales Invoice": "public/js/sales_invoice.js"}` adds two buttons in
the **Embedded PDF** group:

| Button | Server method |
|---|---|
| Prepare XML | `sadc_custom.api.download_xml(id)` |
| Attach XML To PDF | `sadc_custom.api.attach_xml_to_pdf(docname, doctype)` |

| Method | Was | Notes |
|---|---|---|
| `attach_xml_to_pdf` | appended to erpnext `sales_invoice.py` | needs `PyMuPDF`; reads XML files directly instead of an HTTP call with the user's `sid`; read-permission check added |
| `download_xml` | rewrite inside ksa `sales_invoice_additional_fields.py` | debug `msgprint`s dropped; permission check added; also attaches the XML to the invoice |
| `create_sales_invoice_additional_fields_doctype_khayam` | added to ksa `standard_doctypes/sales_invoice.py` | on-demand ZATCA additional-fields creation; no button uses it |

`attach_xml_to_pdf` embeds every `<docname>-AdditionalFields*.xml` attachment into
the rendered PDF and saves it as a private `<docname>.pdf`.

## Class overrides (`override_doctype_class`)

| DocType | Class | Replaces |
|---|---|---|
| Sales Order | `sadc_custom.overrides.sales_order.SADCSalesOrder` | `self.validate_delivery_date()` commented out in `validate` (still runs in `before_update_after_submit`) |
| Notification | `sadc_custom.overrides.notification.SADCNotification` | `load_standard_properties` call commented in frappe `notification.py` |

## ksa_compliance run-time patches (`runtime_patches.py`)

Applied on the first web request / background job of every process:

1. `prevent_cancellation_of_sales_invoice` made a no-op (KSA `before_cancel` hooks
   were commented out), so Sales Invoices can be cancelled.
2. `Einvoice.get_e_invoice_details` also fills `invoice.billing_references` (list)
   for returns / debit notes.
3. `e_invoice.xml` is served from `sadc_custom/templates/ksa/e_invoice.xml`
   (billing reference loop, 2-decimal tax amounts, line-level VAT/amount
   calculation).

## Home workspace + new DocType

- `setup_workspace.py` (on `after_install` and `after_migrate`) adds the
  "Proforma Invoice" shortcut and the SADC layout to the Home workspace.
- `Bank Details` DocType (module SADC Custom, autoname by `title`, fields `title`,
  `disabled`, `bank_details`). It used to live in
  `erpnext/setup/doctype/bank_details/`. `Sales Invoice.bank_term` links to it.

## Core DocType fields

Converted from core JSON edits to Custom Fields and shipped here:

- `Sales Invoice.sadc_ref_no`, `bank_term`, `bank_details`
- `Sales Order.sadc_ref_no`
- v1.1: `Company.company_cr`, `Sales Invoice.company_cr`,
  `Sales Invoice.customer_reference`, `Sales Invoice.delivery_date`,
  `Sales Invoice.bank_account`, `Sales Invoice.s_c_b`,
  `Sales Order.company_cr`, `Sales Order.customer_reference`

Neither of these is part of the app — both are standard ERPNext fields:

- `Sales Order.skip_delivery_note` — standard in v14, v15 and v16.
- `Delivery Note.custom_dimensions_section` — standard in v14.74.0, removed in v15.

They are **not** shipped as fixtures (there is no optional fixture any more).
Reverting the core JSON for them returns them to stock behaviour.

## Why `module` looked empty on some records (fixed in v1.2.0)

`ksa_compliance` ships its own `apps/ksa_compliance/ksa_compliance/ksa_compliance/custom/*.json`
(address, branch, customer, item tax template, mode of payment, payment entry,
pos invoice item, sales invoice, sales invoice item, tax category). On **every
migrate** Frappe runs `sync_customizations()` **after** fixtures, and those files
carry `"module": null`, so 38 custom fields and 9 property setters lost the
`module = "SADC Custom"` tag.

Since v1.2.0 the `after_migrate` hook runs **after** that sync and restores the
tag (`sadc_custom.custom_fields.make_custom_fields` +
`sadc_custom.setup.ensure_property_setter_modules`), so the counts are stable at
59 fields / 160 setters.

## Anomalies / backlog

1. No outstanding core-field conversions. (Earlier builds shipped a wrong
   "optional fixture" for the two standard fields above; removed in v1.1.4.)
2. **Generic field names** (`tax_rate`, `tax_amount`, `total_amount`,
   `customer_reference`, `delivery_date`, `bank_account`, `company_cr`) are site
   custom fields. Before a major ERPNext upgrade, check that the new version does
   not introduce a standard field with the same name.
3. `Customer` field order still references `custom_b2c`, a field that no longer
   exists (stale, harmless).
4. `Sales Invoice.naming_series` default/options are `.` — confirm with finance.
5. Live Error Log had repeated `Workflow Approve threw an error` entries for Sales
   Invoice `024220`–`024222` (Jan 2026); retest after deployment.
6. If `ksa_compliance` is upgraded later, re-check `runtime_patches.py` against the
   new method and template names.

## Not ported, on purpose

- Commented-out code in erpnext `sales_invoice.js` (old Prepare XML / Send To Zatca
  buttons).
- Empty file `erpnext/accounts/doctype/sales_invoice/zatca.py`.
- `repost_required` in Sales Invoice `field_order`/default, `states: []` in
  Maintenance Schedule Item and the reformatted Production Plan Sales Order JSON:
  ERPNext version drift, not SADC changes.
- Core copy of the `SADC Proforma Invoice` print format
  (`erpnext/selling/print_format/sadc_proforma_invoice/`): already shipped as a
  fixture.
- HRMS: no edits found.
