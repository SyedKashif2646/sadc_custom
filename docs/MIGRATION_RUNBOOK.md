# Migration runbook — moving SADC customisations into `sadc_custom`

Goal: the live site keeps working while all customisations move into one app and
`bajrai_customizations` is retired. **Nothing in this document has been executed
yet** — the app was built read-only against the site.

Order: backup → staging → core field cleanup → app install → verify → production.

---

## 0. Non-negotiables

- Take a **full backup with files** before touching anything.
- Do all of this on staging first.
- Do not run `bench update` on this site until HRMS/ERPNext versions are aligned
  (`hrms` is `16.0.0-dev`, ERPNext is v14).
- Keep the API key/secret used for the audit private; rotate it afterwards.

```bash
bench --site <site> backup --with-files
```

Restore on staging:

```bash
bench --site staging --force restore <db-backup>.sql.gz \
  --with-public-files <public-files>.tar \
  --with-private-files <private-files>.tar
```

---

## 1. Why core fields must be removed first

The site currently has six fields **inside ERPNext core DocType JSON**:

| DocType | Field |
|---|---|
| Sales Invoice | `sadc_ref_no`, `bank_term`, `bank_details` |
| Sales Order | `sadc_ref_no`, `skip_delivery_note` |
| Delivery Note | `custom_dimensions_section` |

`sadc_custom` ships these as **Custom Fields**. Frappe refuses to create a Custom
Field with a fieldname that already exists as a DocField, so the core entries have
to go before the app is installed. `install.py` checks this and stops with an
explicit error instead of failing halfway.

The database column (`sadc_ref_no`, …) is **not dropped** when the DocField is
removed — `bench migrate` only syncs metadata, it does not run `DROP COLUMN`. The
new Custom Field uses the same column, so the data stays attached.

Verify that claim on staging before trusting it:

```bash
bench --site staging console
>>> frappe.db.sql("select count(*) from `tabSales Invoice` where ifnull(sadc_ref_no,'') != ''")
```

Note the number. After step 2 it must be identical.

---

## 2. Remove the core field patches (staging)

```bash
cd ~/frappe-bench/apps/erpnext
git status
git diff -- erpnext/accounts/doctype/sales_invoice/sales_invoice.json
git diff -- erpnext/selling/doctype/sales_order/sales_order.json
git diff -- erpnext/stock/doctype/delivery_note/delivery_note.json

git checkout -- \
  erpnext/accounts/doctype/sales_invoice/sales_invoice.json \
  erpnext/selling/doctype/sales_order/sales_order.json \
  erpnext/stock/doctype/delivery_note/delivery_note.json

cd ~/frappe-bench
bench --site staging migrate
bench --site staging clear-cache
```

If `git status` shows many unrelated changes, stop and review — something else has
been patching core and needs the same treatment.

### Plan B (if columns do disappear)

Only if the data check above fails:

1. Restore the staging backup.
2. Keep the core fields, and delete the six corresponding objects from
   `sadc_custom/fixtures/custom_field.json` (they already exist on the site).
3. Re-run the install. The app will then manage everything *except* those six
   fields, which stay in core — the original problem is not solved, so treat
   plan B as temporary.

---

## 3. Install the app (staging)

```bash
cd ~/frappe-bench
bench get-app /path/to/sadc_custom      # or a git URL after you push it
bench --site staging install-app sadc_custom
bench --site staging migrate
bench --site staging clear-cache
```

If the role permissions did not apply for any reason:

```bash
bench --site staging execute sadc_custom.sadc_custom.permissions.sync_proforma_invoice_creator
```

---

## 4. Verification checklist (staging)

Data

- [ ] `sadc_ref_no` values on Sales Invoice / Sales Order unchanged (same count as step 1).
- [ ] `bank_term`, `bank_details` values still shown on the Sales Invoice form.
- [ ] `skip_delivery_note` still hidden on Sales Order.
- [ ] Delivery Note form still opens (the `custom_dimensions_section` break exists).

Fields and layout

- [ ] Sales Invoice form: SADC fields present, `rounded_total` hidden, layout as before.
- [ ] Sales Order form: `sadc_ref_no` in list view, `skip_delivery_note` hidden.
- [ ] Customer / Item / Supplier naming series still hidden.
- [ ] Print Settings has the three SADC checkboxes.

Workflow

- [ ] Sales Order shows `Proforma Invoice New WorkFlow` states.
- [ ] Sales Invoice shows `Sales Invoice Workflow` states.
- [ ] `Proforma Invoice Creator` role exists and can create a Sales Order draft.
- [ ] Approve as Administrator submits the document.
- [ ] Re-test Sales Invoice `024220`–`024222` approval (old Error Log failures).

Printing

- [ ] New Sales Invoice defaults to `SADC Sales Invoice`.
- [ ] New Sales Order defaults to `SADC Proforma Invoice`.
- [ ] Old invoices can still be printed with `SADC Sales Invoice (OLD QR)`.
- [ ] ZATCA QR still renders.

Scripts and notifications

- [ ] Sales Invoice list shows the "Zatca Status" pill.
- [ ] `Proforma Email Notification` and `Sales Invoice Notification` fire on save
      (check Email Queue / Notification Log).
- [ ] Disabled notifications are still disabled.

Smoke test

- [ ] Create + submit one test Sales Order end-to-end with ZATCA.
- [ ] `bench --site staging doctor`
- [ ] Error Log is clean after the smoke test.

---

## 5. Retire `bajrai_customizations`

Only after step 4 passes **and** you have ported its remaining code
(see README → "Known gap"). It has no Doctypes/patches, so most likely it is
`hooks.py` plus a few overrides.

```bash
cd ~/frappe-bench/apps/bajrai_customizations
git log --oneline -20
cat */hooks.py
grep -r "doc_events\|override_doctype_class\|scheduler_events\|jinja" */hooks.py
find . -name "*.py" -not -path "*/node_modules/*"
find . -name "*.js" -not -path "*/node_modules/*"
```

Port anything real into `sadc_custom/hooks.py` (or
`sadc_custom/sadc_custom/api.py` for whitelisted methods), deploy, verify again, then:

```bash
bench --site staging uninstall-app bajrai_customizations
bench --site staging migrate
```

Keep the app folder on disk until production is verified.

---

## 6. Production

1. Announce a maintenance window.
2. `bench --site <prod> backup --with-files`
3. Repeat sections 2 → 4 on production.
4. Keep the old core JSON patch in git history (`git diff` output) in case of rollback.
5. Monitor Error Log and Email Queue for 24 hours.

---

## 7. Rollback

Fast rollback (app only):

```bash
bench --site <site> uninstall-app sadc_custom
bench --site <site> migrate
```

Full rollback:

```bash
bench --site <site> --force restore <db-backup>.sql.gz \
  --with-public-files <public-files>.tar \
  --with-private-files <private-files>.tar
cd apps/erpnext && git checkout -- <the three JSON files>
bench --site <site> migrate
```

---

## 8. After migration (cleanup backlog)

- Fix the HRMS 16 / ERPNext 14 mismatch.
- Remove the leftover `Unicommerce Shipment Manifest` doctype if the ecommerce
  integration is never coming back.
- Remove the stale `custom_b2c` reference from the Customer field order.
- Confirm Sales Invoice `naming_series = "."` is intentional.
- Consider replacing the client-side ZATCA status column with a server-side
  listview field if invoice volume grows.


---

## 8. Additional steps for v1.1 (core / ksa edits)

Do these on staging first, together with section 2.

1. **More core files to revert** (besides the three in section 2):
   ```bash
   cd ~/frappe-bench/apps/erpnext
   git checkout -- erpnext/setup/doctype/company/company.json \
     erpnext/accounts/doctype/sales_invoice/sales_invoice.py \
     erpnext/accounts/doctype/sales_invoice/sales_invoice.js \
     erpnext/selling/doctype/sales_order/sales_order.py \
     erpnext/setup/workspace/home/home.json
   rm -rf erpnext/setup/doctype/bank_details        # now owned by sadc_custom
   rm -f  erpnext/accounts/doctype/sales_invoice/zatca.py
   rm -rf erpnext/selling/print_format/sadc_proforma_invoice
   cd ../frappe && git checkout -- frappe/email/doctype/notification/notification.py
   cd ../ksa_compliance && git checkout -- .
   ```
   Do **not** revert before `sadc_custom` is ready to install; the field/DocType conflicts are checked in `before_install`.
2. `pip install PyMuPDF` in the bench env (already present if the old patch works).
3. Install / migrate as in section 3. `after_migrate` re-applies the Home workspace shortcut.
4. Extra verification:
   - [ ] New fields visible on Sales Invoice / Sales Order / Company (Company CR, Customer Reference, Delivery Date, Bank Account); existing values still there.
   - [ ] Bank Details list opens; `bank_term` on Sales Invoice still resolves.
   - [ ] "Prepare XML" downloads the XML; "Attach XML To PDF" creates `<invoice>.pdf` with the XML embedded.
   - [ ] Sales Order can be saved without the delivery-date validation; editing after submit still validates it.
   - [ ] Standard notifications still send.
   - [ ] A Sales Invoice can be cancelled (ZATCA cancel block removed, as on the old site).
   - [ ] A credit note / debit note produces XML with a `BillingReference`; compare one XML with an old one and run it through ZATCA sandbox/validation.
   - [ ] Home page shows the "Proforma Invoice" shortcut.
5. If `ksa_compliance` is upgraded later, re-check `runtime_patches.py` against the new version (method and template names).
