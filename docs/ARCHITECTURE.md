# Architecture — `sadc_custom`

This app is the single home for SADC customisations. Nothing here patches
ERPNext / ksa_compliance files.

```
sadc_custom/
├── custom_fields.py        # ALL custom fields (single source of truth, version aware)
├── compat.py               # ksa_compliance 0.35.x / 0.63.x feature detection
├── api.py                  # whitelisted methods used by the form script
├── install.py              # before_install guards + after_install
├── setup.py                # idempotent after_migrate steps (notifications, tags)
├── setup_workspace.py      # Home workspace shortcut
├── hooks.py                # wiring (doctype_js, overrides, runtime patches, fixtures)
├── overrides/              # class overrides (Sales Order, Notification)
├── runtime_patches.py      # ksa_compliance method patches (version guarded)
├── templates/ksa/          # e-invoice XML template
├── sadc_custom/doctype/bank_details/
├── public/js/sales_invoice.js
├── fixtures/               # property setters, workflows, notifications, print formats,
│                           # client scripts  (NO custom fields)
└── patches/                # one-off data fixes
```

## Where a customisation belongs

| Customisation | Where | Applied by |
|---|---|---|
| Custom Fields | `custom_fields.py` (`CUSTOM_FIELDS`) | `make_custom_fields()` on after_install + after_migrate |
| Property Setters | `fixtures/property_setter.json` | fixture sync |
| Workflows / states / actions | `fixtures/workflow*.json` | fixture sync |
| Notifications | `fixtures/notification.json` | fixture sync, then `setup.ensure_site_notifications` |
| Print Formats | `fixtures/print_format.json` | fixture sync |
| Client Scripts | `fixtures/client_script.json` | fixture sync |
| Roles (`Proforma Invoice Creator`, `Financial Manager`) | `sadc_custom/permissions.py` | `before_install` + `after_migrate` |
| Role permissions | `data/*.json` | `patches/v1_0/sync_proforma_invoice_creator.py` |
| Form JS | `public/js/sales_invoice.js` | `doctype_js` |
| Server methods | `api.py` | whitelisted |
| Core class behaviour | `overrides/` | `override_doctype_class` |
| KSA internals | `runtime_patches.py` | `before_request` / `before_job` |
| Uploaded files / attachments | site files | `bench backup --with-files` |

## Custom Fields are code, not fixtures

Reason: one field whose `options` doctype is missing makes Frappe skip the whole
`custom_field.json` (`Skipping fixture syncing ... DocType ... not found`) and the
site ends up half installed. Also `ksa_compliance` clears the `module` tag on every
migrate, so a fixture could never keep it.

`make_custom_fields()` is idempotent and:

1. skips a DocType that is not installed,
2. skips a field whose `options` DocType does not exist (version gate — this is how
   0.35 vs 0.63 works),
3. never shadows a standard `DocField`,
4. restores `module = "SADC Custom"`.

### Adding a field

```python
# sadc_custom/custom_fields.py
CUSTOM_FIELDS = {
    "Sales Invoice": [
        {
            "fieldname": "my_field",
            "label": "My Field",
            "fieldtype": "Data",
            "insert_after": "sadc_ref_no",   # must exist in every supported version
        },
    ],
}
```

Then `bench --site <site> migrate`. No fixture export, no patch.

## ksa_compliance 0.35.x vs 0.63.x

| | 0.35.x | 0.63.x |
|---|---|---|
| Signed XML | `File` attachment | `invoice_xml` field / `get_signed_xml()` |
| `ZATCA Return Against Reference` doctype | no | yes |
| ZATCA PDF/A-3B | external CLI | `download_zatca_pdf` |

`compat.py` detects features (never version strings):

* `get_signed_xml(siaf)` — tries `get_signed_xml()`, then `invoice_xml`, then the
  `.xml` attachment.
* `xml_files_for_invoice()` — collects XML from the Additional Fields document and
  from legacy invoice attachments, de-duplicated.
* `api.attach_xml_to_pdf` embeds them with PyMuPDF (pypdf fallback).

### Attachments and PDF generation

* `download_xml` ("Prepare XML") only streams the XML to the browser; it does
  not attach anything.
* `attach_xml_to_pdf` embeds the XML **inside** the PDF and attaches the PDF
  together with the signed XML (Additional Fields) files. Before rendering it
  inlines local `img` sources and CSS `url()` values
  (`/files`, `/private/files`) as data URIs. If a local image is missing/stale it
  is replaced with a 1x1 transparent pixel, because wkhtmltopdf treats any broken
  image as a fatal error. If wkhtmltopdf still reports a broken image (for
  example an unreachable external image), the PDF is retried with every non-data
  image blanked out, so QR and text are always produced. The same code works on
  v14, v15 and v16.
* The invoice QR image is attached automatically as soon as ksa_compliance
  generates it (`Sales Invoice Additional Fields -> on_update`, synchronous or
  background), and again just before the PDF is created, so it is present on
  submit even if the "Attach XML To PDF" button is never pressed. A
  ``sadc_qr_attached`` realtime event reloads the open invoice form so the new
  attachment is visible immediately.
* XML files are attached once per file name, together with the PDF, so repeated
  button clicks do not create duplicates.

Fields that reference 0.63-only doctypes are skipped on 0.35 and created
automatically after the next migrate on 0.63+.

`runtime_patches.py` is applied from `before_request` / `before_job`, **and** from
the `Sales Invoice` / `POS Invoice` class overrides (`validate` and `cancel` call
`apply()` before `super()`). The overrides are what cover `bench console` and
`bench execute`, where `before_request` never fires.

Version policy:

* **allow cancellation** and **billing references** are feature detected and applied
  on every ksa_compliance version (they simply do nothing if the target no longer
  exists, and log a warning instead of failing silently).
* The billing-reference patch only fills `invoice.billing_references` when it is
  empty. ksa_compliance 0.63+ builds that list itself (from `return_against` and
  additional references) ? overwriting it would drop the BillingReference from
  credit/debit note XML and ZATCA could reject the invoice.
* **e_invoice.xml template override** is only applied on ksa_compliance **0.35.x**.
  Newer versions changed the template/model, so it is skipped with an explicit log
  line ? re-check it after every ksa upgrade.

`runtime_patches.status()` returns what was actually applied in the current
process. Each patch is independent and fail-safe.

## Notifications

Frappe's `Notification.onload` / `send` import
`<app>.<module>.notification.<name>` for `is_standard = 1`. The five site level
notifications have no template module anywhere, so they must stay
`is_standard = 0`; `setup.ensure_site_notifications()` enforces this on every
migrate. `overrides/notification.py` additionally makes
`load_standard_properties()` a no-op as a safety net.

## Legacy fields for ERPNext's own v14 patches

`legacy_fields.py` (run from `before_migrate`, before schema sync and before
ERPNext's `post_model_sync` patches) re-creates fields that newer ERPNext versions
removed from the DocType JSON but older patches still read. It only acts while the
patch is still pending (`Patch Log` check) and only when the installed ERPNext JSON
no longer defines the field - a v14 site or a fresh v16 site gets nothing.

| Field | Needed by |
|---|---|
| `Accounts Settings.acc_frozen_upto` (Date) | `erpnext.patches.v14_0.single_to_multi_dunning` |

Add new entries to ``LEGACY_FIELDS`` in `sadc_custom/legacy_fields.py`.

## v16 note: `item_wise_tax_detail` was removed

ERPNext v16 deleted `Sales Taxes and Charges.item_wise_tax_detail`. The SADC print
formats parsed it with `json.loads(row.item_wise_tax_detail)`, which crashed with
`the JSON object must be str, bytes or bytearray, not DebugUndefined`. They now read
the value only when it exists and fall back to `row.rate` / `tax_amount`, so the
output on v14/v15 is unchanged and v16 renders. The Jinja namespace hack
`{% set total.amount = ... %}` was also replaced by a normal variable (Jinja 3 safe).

## Compat fields (fields KSA stopped creating)

`compat_fields.py` creates a few fields **only when they are missing**. Some
ksa_compliance releases create them (v14 / migrated sites), newer ones do not (fresh
v16) - the SADC print formats still use them. Existing fields are never modified, so
the original module and data stay untouched.

| Field | Used by |
|---|---|
| `Company.company_name_in_arabic` | SADC Sales Invoice / Proforma headers |
| `Customer.customer_name_in_arabic` | SADC header (Arabic customer name) |
| `Address.address_in_arabic` | SADC header (Arabic address) |
| `Sales Invoice.customer_name_in_arabic` | read only, fetched from Customer |
| `Sales Order.customer_name_in_arabic` | read only, fetched from Customer |

Add new entries to ``COMPAT_FIELDS`` in `sadc_custom/compat_fields.py`.

## Frappe v16 note: File field permissions

Frappe v16 enforces **field level permissions** in `frappe.get_list` / `frappe.get_all`.
Filtering `File` on `attached_to_name` throws
`You do not have permission to access field: File.attached_to_name` - which broke the
SADC print formats and XML helpers. Print formats and `sadc_custom/compat.py` therefore
look files up with `frappe.db.get_all` (DB level, no permission layer). This works
unchanged on v14 and v15.

## Migrate flow (why order matters)

```
sync schema → patches → sync_fixtures → sync_customizations (KSA clears tags)
            → after_migrate hooks  (make_custom_fields, retag, notifications, workspace)
```

Everything in `after_migrate` therefore wins over fixtures and KSA's own sync.

## Testing matrix

| Site | ksa_compliance | Expected |
|---|---|---|
| fresh 0.63 | 0.63.x | 59 fields (all), 160 property setters |
| fresh 0.35 | 0.35.x | 58 fields (`custom_return_against_additional_references` skipped), 160 setters |
| upgrade 0.35 → 0.63 | 0.63.x | next migrate adds the missing 59th field |

Always test on a **copy** of production, with `bench backup --with-files` first.
