# SADC Custom

Single Frappe/ERPNext app that owns **all SADC business customisations** for
`sadc.metadaftr.com`, so nothing lives in ERPNext / KSA Compliance / HRMS core
files and `bajrai_customizations` stays retired.

- Module: **SADC Custom**
- App name: `sadc_custom`
- Version: **1.1.6**
- Built for: Frappe 14 / ERPNext 14 (frappe 14.81.3, erpnext 14.74.0)
- Verified against live `sadc.metadaftr.com` and the local site `172.28.89.82:8001`
- License: MIT

---

## What is inside

| Component | Count | What it is |
|---|---:|---|
| `fixtures/custom_field.json` | **59** | every site owned custom field (`is_system_generated = 0`) |
| `fixtures/property_setter.json` | **160** | layouts, hidden/print flags, rounding, naming series, default print formats |
| `fixtures/workflow.json` | 3 | Sales Order + Sales Invoice approval workflows (2 active, 1 inactive) |
| `fixtures/workflow_state.json` | 6 | Draft / Pending / Reviewed / Approved / Rejected / Cancelled |
| `fixtures/workflow_action_master.json` | 4 | Send for Approval / Review / Approve / Reject |
| `fixtures/notification.json` | 5 | site level notifications; the other 6 come from ERPNext / HRMS themselves |
| `fixtures/print_format.json` | 4 | SADC Sales Invoice, OLD QR, SADC Proforma Invoice, disabled draft |
| `fixtures/client_script.json` | 1 | Sales Invoice list "Zatca Status" pill |
| `data/proforma_invoice_creator_permissions.json` | 25 | role permissions, applied by a patch |
| `public/js/sales_invoice.js` | — | `doctype_js`: Prepare XML / Attach XML To PDF buttons |
| `sadc_custom/api.py` | 3 methods | `download_xml`, `attach_xml_to_pdf`, `create_sales_invoice_additional_fields_doctype_khayam` |
| `overrides/` | 2 | `Sales Order`, `Notification` class overrides |
| `runtime_patches.py` | 3 patches | KSA cancellation block, billing references, e-invoice XML template |
| `templates/ksa/e_invoice.xml` | — | patched ZATCA invoice XML template |
| `doctype/bank_details` | 1 | `Bank Details` DocType (was in ERPNext core) |
| `setup_workspace.py` | — | Home workspace "Proforma Invoice" shortcut, re-applied on migrate |

Details for every item: [`docs/CUSTOMIZATION_INVENTORY.md`](docs/CUSTOMIZATION_INVENTORY.md).
Exact core diffs that were ported: [`docs/reference_diffs/`](docs/reference_diffs/).

---

## Ownership rule (important for upgrades)

```text
Custom Field.is_system_generated = 0   ->  shipped by sadc_custom (59)
Custom Field.is_system_generated = 1   ->  created by ksa_compliance / hrms (77)
```

Only site owned fields are bundled. Duplicating app generated fields would
overwrite the owning app's definitions on every `bench migrate` and break future
upgrades of that app.

---

## Two fields that are NOT part of this app

| DocType | Field | Why |
|---|---|---|
| Sales Order | `skip_delivery_note` | **standard ERPNext field** in v14, v15 and v16 |
| Delivery Note | `custom_dimensions_section` | standard ERPNext v14 field (removed in v15) |

Neither is a SADC customisation, so the app does not ship them and there is no
optional fixture any more. Reverting the core JSON for these two simply returns
them to stock behaviour.

---

## Requirements

- Frappe 14 / ERPNext 14
- `ksa_compliance` and `hrms` (fixtures reference their doctypes and fields)
- `PyMuPDF` for `attach_xml_to_pdf` (already in `install_requires`)

**Install order matters:**

```bash
bench --site <site> install-app ksa_compliance     # if not installed yet
bench --site <site> install-app hrms               # if not installed yet
bench --site <site> migrate                        # <- creates ZATCA Return Against Reference etc.
bench --site <site> install-app sadc_custom
```

`before_install` checks the required DocTypes (`ZATCA Return Against Reference`,
`Additional Buyer IDs`, `Additional Seller IDs`, `Sales Invoice Additional Fields`,
`Employee`, `Salary Slip`) and refuses to install if they are missing, so you never
get a half-imported app again.

> **Symptom / fix:** `Skipping fixture syncing from the file custom_field.json.
> Reason: DocType ZATCA Return Against Reference not found` means the site has
> `ksa_compliance` installed but **not migrated**. Run
> `bench --site <site> migrate`, then re-run the install (or `bench migrate` if the
> app is already installed) — all 59 fields and 160 property setters import.

---

## Testing the app (fresh site)

```bash
# 1. apps present in the bench
bench --site <site> list-apps           # expect erpnext, hrms, ksa_compliance

# 2. make sure those apps are migrated on this site
bench --site <site> migrate

# 3. install
bench --site <site> install-app sadc_custom
bench --site <site> migrate
bench build --app sadc_custom
bench --site <site> clear-cache

# 4. counts (right after install)
bench --site <site> execute frappe.db.sql --kwargs \
  '{"query":"select module, count(*) c from `tabCustom Field` group by module","as_dict":1}'
bench --site <site> execute frappe.db.sql --kwargs \
  '{"query":"select module, count(*) c from `tabProperty Setter` group by module","as_dict":1}'
```

Expected: 59 custom fields and 160 property setters with `SADC Custom` (after a
later `bench migrate`, KSA clears the `module` tag on 38 fields / 9 setters — the
records still exist, see inventory).

UI checks: Sales Invoice form (SADC fields, default print format), Sales Order
workflow, "Zatca Status" list column, Prepare XML / Attach XML To PDF buttons,
`Bank Details` list, Home workspace shortcut.

---

## Install

```bash
bench get-app /path/to/sadc_custom      # or the git URL
bench --site <site> install-app sadc_custom
bench --site <site> migrate
bench build --app sadc_custom
bench --site <site> clear-cache
```

On a site where ERPNext / KSA core files are still patched, read
[`docs/MIGRATION_RUNBOOK.md`](docs/MIGRATION_RUNBOOK.md) first — `before_install`
reads `fixtures/custom_field.json` and refuses to install while any of those
fieldnames is still a core `DocField`, printing the conflict list.

---

## Form script + server API

`hooks.py`:

```python
doctype_js = {"Sales Invoice": "public/js/sales_invoice.js"}
```

| Button | Endpoint |
|---|---|
| Prepare XML | `sadc_custom.api.download_xml?id=<Sales Invoice Additional Fields>` |
| Attach XML To PDF | `sadc_custom.api.attach_xml_to_pdf` |

These methods used to live in ERPNext / ksa_compliance source files and are now
app code, so core can be reverted to stock:

| Method | Was |
|---|---|
| `attach_xml_to_pdf` | appended to `erpnext/.../sales_invoice.py` |
| `download_xml` | rewritten inside ksa `sales_invoice_additional_fields.py` |
| `create_sales_invoice_additional_fields_doctype_khayam` | added to ksa `standard_doctypes/sales_invoice.py` |

`attach_xml_to_pdf` embeds every `<docname>-AdditionalFields*.xml` attachment into
the rendered PDF with PyMuPDF and saves it as a private `<docname>.pdf`.

`overrides/` and `runtime_patches.py` replace the remaining core / KSA edits
(delivery-date validation, notification standard properties, ZATCA cancellation,
billing references, e-invoice XML). See the inventory for the full list.

---

## Re-exporting fixtures

```bash
bench --site <site> export-fixtures --app sadc_custom
```

> **Important:** `ksa_compliance` re-applies its own `custom/*.json` on every
> migrate with `module = null`, so 38 fields / 9 property setters lose the
> `module = "SADC Custom"` tag. `bench export-fixtures` (which filters on module)
> will therefore only see a subset. Use `scripts/export_from_site.py` for a
> complete export — it filters on `is_system_generated = 0`.

Or from a running site without bench (read only, no credentials stored):

```powershell
$env:SADC_SITE="http://172.28.89.82:8001"
$env:SADC_API_KEY="<key>"
$env:SADC_API_SECRET="<secret>"
python scripts/export_from_site.py
```

It exports `is_system_generated = 0` custom fields, all property setters, the
workflows, notifications, SADC print formats and client scripts.

## Compare two sites (read only)

```powershell
$env:A_URL="https://sadc.metadaftr.com"; $env:A_KEY="..."; $env:A_SECRET="..."
$env:B_URL="http://172.28.89.82:8001";    $env:B_KEY="..."; $env:B_SECRET="..."
python scripts/compare_sites.py --out comparison-report.md
```

---

## Repository layout

```
sadc_custom/
├── sadc_custom/
│   ├── hooks.py                  # fixtures, doctype_js, overrides, runtime patches
│   ├── install.py                # fixture driven core-field guard
│   ├── runtime_patches.py
│   ├── setup_workspace.py
│   ├── api.py
│   ├── overrides/{sales_order,notification}.py
│   ├── templates/ksa/e_invoice.xml
│   ├── doctype/bank_details/
│   ├── public/js/sales_invoice.js
│   ├── fixtures/*.json
│   ├── data/*.json
│   └── patches/v1_0/
├── scripts/{export_from_site,compare_sites}.py
├── docs/{CUSTOMIZATION_INVENTORY,MIGRATION_RUNBOOK}.md
├── docs/reference_diffs/
├── setup.py / pyproject.toml / MANIFEST.in
└── README.md
```

---

## Rollback

```bash
bench --site <site> uninstall-app sadc_custom
```

Take a backup first — custom field data lives in real database columns.
