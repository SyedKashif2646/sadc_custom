# SADC Custom

Single Frappe/ERPNext app that owns **all SADC business customisations** for
`sadc.metadaftr.com`, so that nothing lives in ERPNext/KSA Compliance/HRMS core
files and the old `bajrai_customizations` app can be retired.

- Module: **SADC Custom**
- App name: `sadc_custom`
- Version: `1.0.0`
- Built for: Frappe Framework 14 / ERPNext 14 (site currently on frappe 14.81.3, erpnext 14.74.0)
- License: MIT

---

## What is inside

| Fixture file | Records | What it is |
|---|---:|---|
| `fixtures/custom_field.json` | 14 | SADC owned custom fields, including the 6 fields that used to be patched straight into core DocType JSON (`sadc_ref_no`, `bank_term`, `bank_details`, `skip_delivery_note`, `custom_dimensions_section`) |
| `fixtures/property_setter.json` | 152 | Form layout, hidden/print flags, rounding removal, naming series, default print formats, list view columns |
| `fixtures/workflow.json` | 3 | Sales Order + Sales Invoice approval workflows (2 active, 1 inactive kept as-is) |
| `fixtures/workflow_state.json` | 6 | Draft / Pending / Reviewed / Approved / Rejected / Cancelled |
| `fixtures/workflow_action_master.json` | 4 | Send for Approval / Review / Approve / Reject |
| `fixtures/notification.json` | 11 | Proforma, Sales Invoice, Fiscal Year and HR notifications |
| `fixtures/print_format.json` | 4 | `SADC Sales Invoice`, `SADC Sales Invoice (OLD QR)`, `SADC Proforma Invoice`, `sadc sale invoice print` |
| `fixtures/client_script.json` | 1 | Sales Invoice list view "Zatca Status" column |
| `public/js/sales_invoice.js` | 1 | `doctype_js` form script: "Prepare XML" and "Attach XML To PDF" buttons in the **Embedded PDF** group |
| `data/proforma_invoice_creator_permissions.json` | 25 | Role permissions applied by a patch (Custom DocPerm is a child table and cannot be a fixture) |

The `Proforma Invoice Creator` role itself is created by the install code
(`sadc_custom.sadc_custom.permissions.ensure_role`), not as a fixture — fixture
sync deletes and re-inserts documents, which would drop the role's existing user
assignments.

All print formats ship as `standard = No`: they were created in the UI on the site,
are not files inside an app, and a standard print format is protected from editing.

No Workspace is shipped — the module is registered as **SADC Custom** but has no
Desk page of its own. Add one from *Workspace > New Workspace* if you want a
sidebar entry.

Full details, per-DocType breakdown and the audit findings are in
[`docs/CUSTOMIZATION_INVENTORY.md`](docs/CUSTOMIZATION_INVENTORY.md).

---

## Form script (`doctype_js`)

`sadc_custom/public/js/sales_invoice.js` is loaded on every Sales Invoice form via:

```python
doctype_js = {"Sales Invoice": "public/js/sales_invoice.js"}
```

It adds two buttons to the Sales Invoice form under the **Embedded PDF** group:

- **Prepare XML** — looks up `Sales Invoice Additional Fields` for the invoice and
  opens `...sales_invoice_additional_fields.download_xml?id=<name>`.
- **Attach XML To PDF** — calls
  `erpnext.accounts.doctype.sales_invoice.sales_invoice.attach_xml_to_pdf`.

> The JS is copied verbatim from `bajrai_customizations`. It calls
> `attach_xml_to_pdf` on the **ERPNext core module path**. That method does not
> exist in stock ERPNext 14, so it is currently coming from a core patch on the
> server. Before reverting core patches (migration runbook step 2), check:
>
> ```bash
> cd apps/erpnext
> git diff -- erpnext/accounts/doctype/sales_invoice/sales_invoice.py
> ```
>
> If it is there, move that function into `sadc_custom/sadc_custom/api.py`,
> expose it with `@frappe.whitelist()`, and update the JS `method:` path — or keep
> the core patch. The other button only uses the `ksa_compliance` app, which is fine.

---

## Requirements

- Frappe 14 / ERPNext 14
- `ksa_compliance` and `hrms` are expected to be installed. The fixtures reference
  fields/doctypes that those apps create (ZATCA fields, `Sales Invoice Additional
  Fields`, HR fields in field orders and notifications). The app hard-depends only
  on ERPNext, but installing it without those apps will fail on some fixtures.
- `hrms` on this site is `16.0.0-dev` (develop) while ERPNext is v14. That is an
  unsupported combination and should be fixed separately — see the inventory doc.

---

## Install on a fresh site

```bash
bench get-app /path/to/sadc_custom        # or: bench get-app <git-url>
bench --site <site> install-app sadc_custom
bench --site <site> migrate
```

The app installs:

1. the `Proforma Invoice Creator` role and its permissions,
2. all custom fields, property setters, workflows, notifications, print formats
   and the client script,
3. the default print format for Sales Invoice / Sales Order (already shipped as
   property setters, so it is applied automatically).

---

## Install on the existing live site

Read [`docs/MIGRATION_RUNBOOK.md`](docs/MIGRATION_RUNBOOK.md) **before** running
anything. Short version:

1. Full backup (`bench --site <site> backup --with-files`).
2. Restore on staging and work there first.
3. Remove the 6 fields from ERPNext core DocType JSON (`git checkout` the three
   JSON files + `bench migrate`), because SADC Custom now ships them as Custom
   Fields. Database columns are kept, so existing values stay.
4. `bench --site <site> install-app sadc_custom`.
5. Verify against the checklist in the runbook, then repeat on production.

`install.py` refuses to install while the conflicting core fields are still
present and prints the exact commands, so you cannot half-install by accident.

---

## What is intentionally NOT in this app

These are **not** SADC customisations, they are features of other installed apps.
Bundling them would fight with that app's own migrations:

- ZATCA fields created by `ksa_compliance`: `company_trn`, `ksa_einv_qr`,
  `customer_name_in_arabic`, `is_zero_rated`, `is_exempt`,
  `custom_zatca_item_tax_category`, `custom_zatca_payment_means_code`,
  VAT/TIN/Additional Buyer IDs fields, etc.
- HRMS fields on Employee / Department / Designation / Company (`leave_approver`,
  `expense_approver`, payroll accounts, health insurance, skills, …).
- KSA Compliance and HRMS print formats.

`Custom Field` fixtures would overwrite those definitions on every `bench migrate`
and break future upgrades of those apps.

---

## Known gap: `bajrai_customizations` Python logic

The old app has no Doctypes, no patches and no fixtures of its own — it is a
hooks/override-only app, and its `.py` / `.js` code cannot be read through the
REST API. Everything that was visible in the database (fields, property setters,
workflows, notifications, print formats, client script, role permissions) is
reproduced here.

Before uninstalling `bajrai_customizations`, port whatever is left in its source:

```bash
cd apps/bajrai_customizations
git log --oneline -20
cat */hooks.py                       # doc_events, override_doctype_class, scheduler_events
find . -name "*.py" -not -path "*/node_modules/*"
find . -name "*.js" -not -path "*/node_modules/*"
```

Move any `doc_events` / `override_doctype_class` / `scheduler_events` entries into
`sadc_custom/hooks.py`, and move whitelisted API methods into
`sadc_custom/sadc_custom/api.py`. Keep the module name `SADC Custom` for anything
that is exported as a fixture.

Checklist of things that are most likely to be in that app (verify each):

- `skip_delivery_note` on Sales Order is hidden and probably used by a hook that
  skips delivery note creation.
- `bank_term` / `bank_details` on Sales Invoice feed the print format.
- Workflow transitions may have server-side checks beyond the standard Workflow
  engine (the live Error Log has repeated "Workflow Approve threw an error" entries
  for Sales Invoice 024220–024222 in January 2026).
- The `Custom Zatca Status` client script reads `Sales Invoice Additional Fields`.

---

## Re-exporting fixtures after a change on the site

The fixtures in this repo were generated read-only from the live site with
`scripts/export_from_site.py`. After you change a customisation in the UI:

```bash
bench --site <site> export-fixtures --app sadc_custom
```

`hooks.py` already scopes the export with `module = "SADC Custom"` filters, so only
this app's records are written back to `sadc_custom/fixtures/`.

To regenerate from a site with the standalone script (read only, no bench needed):

```powershell
$env:SADC_SITE="https://sadc.metadaftr.com"
$env:SADC_API_KEY="<key>"
$env:SADC_API_SECRET="<secret>"
python scripts/export_from_site.py
```

The script never writes to the site and never stores credentials.

---

## Repository layout

```
sadc_custom/
├── sadc_custom/
│   ├── hooks.py              # fixtures + doctype_js + install hooks
│   ├── install.py            # install guards + after_install
│   ├── modules.txt           # "SADC Custom"
│   ├── patches.txt
│   ├── fixtures/*.json
│   ├── data/*.json
│   ├── public/js/sales_invoice.js
│   ├── patches/v1_0/         # role permission sync
│   └── sadc_custom/
│       └── permissions.py
├── scripts/export_from_site.py
├── docs/
│   ├── CUSTOMIZATION_INVENTORY.md
│   └── MIGRATION_RUNBOOK.md
├── setup.py / pyproject.toml / MANIFEST.in
└── README.md
```

---

## Rollback

```bash
bench --site <site> uninstall-app sadc_custom
```

Uninstalling removes the app and its fixtures' records (custom fields, property
setters, workflows, notifications, print formats, client script, role). Take a
backup first — custom field data is stored in real columns and is preserved by
Frappe, but always restore from backup if anything looks wrong.


## v1.1 additions

Everything that was edited directly inside erpnext, frappe and ksa_compliance on the server is now owned by this app:
8 more Custom Fields, the `Bank Details` DocType, `sadc_custom.api` (attach/download XML, manual ZATCA fields creation),
Sales Order and Notification class overrides, ksa_compliance run-time patches (cancel guard, billing references,
`e_invoice.xml`), and the Home workspace shortcut. See `docs/CUSTOMIZATION_INVENTORY.md` (last section) and
`docs/MIGRATION_RUNBOOK.md` section 8. Requires `PyMuPDF`.
