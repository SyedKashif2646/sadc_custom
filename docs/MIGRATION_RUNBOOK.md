# Migration runbook — `sadc_custom` v1.1.6

Goal: one app owns every SADC customisation, ERPNext / KSA core stays stock, and
the site is safe to upgrade. **Nothing here was executed by the agent** — the app
was generated read-only from the local site and verified against live.

Order: backup → staging → core cleanup → install → verify → production.

---

## 0. Preconditions

- Full backup with files:
  ```bash
  bench --site <site> backup --with-files
  ```
- Restore on staging first:
  ```bash
  bench --site staging --force restore <db>.sql.gz \
    --with-public-files <public>.tar --with-private-files <private>.tar
  ```
- `ksa_compliance`, `hrms` and `PyMuPDF` must be present.
- Do **not** run `bench update` until the version mismatch is resolved. On live
  `hrms` is `16.0.0-dev` (develop) against ERPNext 14 — local already runs
  `hrms 14.38.2`.

---

## 1. Why core files must be reverted

`sadc_custom` ships these as **Custom Fields**, so they cannot stay in the core
DocType JSON (Frappe refuses to create a duplicate fieldname):

| DocType | Fields |
|---|---|
| Sales Invoice | `sadc_ref_no`, `bank_term`, `bank_details`, `customer_reference`, `company_cr`, `delivery_date`, `bank_account`, `s_c_b` |
| Sales Order | `sadc_ref_no`, `customer_reference`, `company_cr` |
| Company | `company_cr` |

`install.py` reads `fixtures/custom_field.json` (59 records) and aborts before
writing anything if any of them is still a core `DocField`, printing the conflict
list.

`bench migrate` only syncs metadata — it does **not** drop the database column, so
existing values stay attached to the new Custom Fields.

---

## 2. Revert the patched core files (staging)

```bash
cd ~/frappe-bench/apps/erpnext
git status

git checkout -- \
  erpnext/accounts/doctype/sales_invoice/sales_invoice.json \
  erpnext/accounts/doctype/sales_invoice/sales_invoice.py \
  erpnext/accounts/doctype/sales_invoice/sales_invoice.js \
  erpnext/selling/doctype/sales_order/sales_order.json \
  erpnext/selling/doctype/sales_order/sales_order.py \
  erpnext/stock/doctype/delivery_note/delivery_note.json \
  erpnext/setup/doctype/company/company.json \
  erpnext/setup/workspace/home/home.json

rm -rf erpnext/setup/doctype/bank_details        # now owned by sadc_custom
rm -f  erpnext/accounts/doctype/sales_invoice/zatca.py
rm -rf erpnext/selling/print_format/sadc_proforma_invoice

cd ../frappe && git checkout -- frappe/email/doctype/notification/notification.py
cd ../ksa_compliance && git checkout -- .

cd ~/frappe-bench
bench --site staging migrate
bench --site staging clear-cache
```

Take data readings before and after:

```bash
bench --site staging console
>>> frappe.db.sql("select count(*) from `tabSales Invoice` where ifnull(sadc_ref_no,'') != ''")
>>> frappe.db.sql("select count(*) from `tabSales Order` where ifnull(skip_delivery_note,'') != ''")
```

### Plan B (if columns do disappear)

Restore the backup and keep the affected fields in core for now. The app does not
ship them, so there is nothing to copy in.

---

## 3. Install the app (staging)

```bash
cd ~/frappe-bench
# make sure the dependent apps are migrated on this site first
bench --site staging migrate

bench get-app /path/to/sadc_custom        # or the git URL
bench --site staging install-app sadc_custom
bench --site staging migrate
bench build --app sadc_custom
bench --site staging clear-cache
```

If role permissions did not apply:

```bash
bench --site staging execute sadc_custom.sadc_custom.permissions.sync_proforma_invoice_creator
```

`after_migrate` re-applies the Home workspace shortcut automatically.

---

## 4. Verification checklist (staging)

Data

- [ ] `sadc_ref_no` values on Sales Invoice / Sales Order unchanged.
- [ ] `bank_term`, `bank_details` values still on the Sales Invoice form.
- [ ] `skip_delivery_note` still hidden on Sales Order and still has values.
- [ ] Delivery Note form opens.

Fields and layout

- [ ] Sales Invoice shows all 13 SADC fields (SADC Reference, bank fields,
      Return/Debit Reason, Customer Reference, Company CR, Delivery Date, `s_c_b`,
      ZATCA discount reason, return references).
- [ ] Branch shows the ZATCA branch configuration and `Branch IDs` table.
- [ ] Payment Entry shows `Posting Time`, `Prepayment Invoice`, description.
- [ ] `rounded_total` / `base_rounded_total` hidden; layouts unchanged.
- [ ] Customer / Item / Supplier naming series hidden.
- [ ] Print Settings has the three SADC checkboxes.

Workflow

- [ ] Sales Order shows `Proforma Invoice New WorkFlow` states.
- [ ] Sales Invoice shows `Sales Invoice Workflow` states.
- [ ] `Proforma Invoice Creator` can create a draft Sales Order, cannot submit.
- [ ] Administrator can Approve and the document submits.
- [ ] Retest Sales Invoice `024220`–`024222` approval.

Printing / ZATCA

- [ ] Sales Invoice defaults to `SADC Sales Invoice`; Sales Order to `SADC Proforma Invoice`.
- [ ] Old invoices still print with `SADC Sales Invoice (OLD QR)`.
- [ ] ZATCA QR renders; list view shows the "Zatca Status" pill.
- [ ] **Prepare XML** downloads the XML.
- [ ] **Attach XML To PDF** creates `<invoice>.pdf` with the XML embedded.
- [ ] A credit / debit note produces XML with a `BillingReference`
      (compare with an old XML, run it through ZATCA sandbox).
- [ ] Sales Invoice can be cancelled (ZATCA cancel block removed).

Notifications / overrides

- [ ] `Proforma Email Notification` and `Sales Invoice Notification` fire.
- [ ] Disabled notifications stay disabled.
- [ ] Sales Order saves without the delivery-date validation; editing after submit
      still validates it.
- [ ] Standard notifications still send (`Notification` override).

Smoke test

- [ ] One full Sales Order → Proforma → Sales Invoice → ZATCA submit/cancel cycle.
- [ ] `bench --site staging doctor`
- [ ] Error Log clean; Home page shows the "Proforma Invoice" shortcut.

---

## 5. Two fields that are NOT part of the app

`Sales Order.skip_delivery_note` is a standard ERPNext field in v14/v15/v16, and
`Delivery Note.custom_dimensions_section` is a standard v14 field (removed in v15).
Neither is a SADC customisation, so there is no fixture to enable — after the core
JSON is reverted they return to stock behaviour. Verify their data before/after:

```bash
bench --site <site> console
>>> frappe.db.sql("select count(*) from `tabSales Order` where ifnull(skip_delivery_note,'') != ''")
>>> frappe.db.sql("select count(*) from `tabDelivery Note` where ifnull(custom_dimensions_section,'') != ''")
```

---

## 6. Retire `bajrai_customizations`

Its only code was the Sales Invoice form script, now in
`sadc_custom/public/js/sales_invoice.js` with the two server methods moved into
`sadc_custom/api.py`. Before uninstalling on live:

```bash
cd ~/frappe-bench/apps/bajrai_customizations
cat */hooks.py
git log --oneline -20
find . -name "*.py" -o -name "*.js" | grep -v node_modules
```

Then:

```bash
bench --site <site> uninstall-app bajrai_customizations
bench --site <site> migrate
```

---

## 7. Production

1. Maintenance window.
2. `bench --site <prod> backup --with-files`
3. Sections 2 → 4 on production.
4. `bench build --app sadc_custom` + clear cache.
5. Watch Error Log, Email Queue and the ZATCA integration log for 24h.

---

## 8. Rollback

App only:

```bash
bench --site <site> uninstall-app sadc_custom
bench --site <site> migrate
```

Full:

```bash
bench --site <site> --force restore <db>.sql.gz \
  --with-public-files <public>.tar --with-private-files <private>.tar
cd apps/erpnext && git checkout -- <the reverted files>
bench --site <site> migrate
```

---

## 9. Before the actual ERPNext upgrade

The app contains site owned fields with generic names (`tax_rate`, `tax_amount`,
`total_amount`, `customer_reference`, `delivery_date`, `bank_account`,
`company_cr`). If the new ERPNext version adds a standard field with the same name,
`bench migrate` will fail with "A field with the name X already exists".

```bash
bench --site staging console
>>> import json
>>> rows = json.load(open("apps/sadc_custom/sadc_custom/fixtures/custom_field.json"))
>>> [f"{r['dt']}.{r['fieldname']}" for r in rows
...  if frappe.db.exists("DocField", {"parent": r["dt"], "fieldname": r["fieldname"]})]
```

Delete those entries from the fixture (the standard field now owns the name)
before `bench update`.

Also on the backlog: remove the stale `custom_b2c` reference in the Customer field
order, confirm the Sales Invoice `naming_series = .`, and re-check
`runtime_patches.py` after any `ksa_compliance` upgrade.
