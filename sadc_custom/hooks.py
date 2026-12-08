# Copyright (c) 2026, SADC
# License: MIT. See LICENSE

app_name = "sadc_custom"
app_title = "SADC Custom"
app_publisher = "SADC"
app_description = (
	"Single home for every SADC business customisation on ERPNext: custom fields, "
	"property setters, approval workflows, notifications, print formats and client scripts."
)
app_email = "it@metadaftr.com"
app_license = "MIT"

# ---------------------------------------------------------------------------
# Form scripts
# ---------------------------------------------------------------------------
doctype_js = {"Sales Invoice": "public/js/sales_invoice.js"}

# ---------------------------------------------------------------------------
# Class overrides (replace edits that used to live inside erpnext / frappe core)
# ---------------------------------------------------------------------------
override_doctype_class = {
	"Sales Order": "sadc_custom.overrides.sales_order.SADCSalesOrder",
	"Notification": "sadc_custom.overrides.notification.SADCNotification",
}

# ksa_compliance run-time patches (replace edits made inside ksa_compliance 0.35.0).
# Applied lazily on first web request / background job in each process.
before_request = ["sadc_custom.runtime_patches.apply"]
before_job = ["sadc_custom.runtime_patches.apply"]

# `before_request` / `before_job` do not run for `bench console` or `bench execute`.
# Applying once while hooks are being loaded (which happens before any document
# method, including cancel) covers those CLI cases too. Failures are swallowed so
# hook loading can never break.
try:
	from sadc_custom.runtime_patches import apply as _apply_runtime_patches

	_apply_runtime_patches()
except Exception:
	pass

# Re-apply idempotent setup after every migrate (fields, module tags,
# notification flags, Home workspace). This runs after ksa_compliance's own
# custom/*.json sync, so it wins.
after_migrate = [
	"sadc_custom.custom_fields.make_custom_fields",
	"sadc_custom.setup.ensure_property_setter_modules",
	"sadc_custom.setup.ensure_site_notifications",
	"sadc_custom.setup_workspace.ensure_home_shortcut",
]

# Install order dependency. ksa_compliance and hrms are also expected on the site
# because the Sales Invoice / HR doctypes are customised around them, but the app
# itself only hard-depends on ERPNext.
required_apps = ["frappe/erpnext"]

# ---------------------------------------------------------------------------
# Installation
# ---------------------------------------------------------------------------
before_install = "sadc_custom.install.before_install"
after_install = "sadc_custom.install.after_install"

# ---------------------------------------------------------------------------
# Fixtures
#
# These are exported with:
#   bench --site <site> export-fixtures --app sadc_custom
#
# and are imported automatically on install / migrate.
#
# NOTE: Frappe imports every *.json file in fixtures/ alphabetically (hooks order
# is only used by `bench export-fixtures`). That is fine here because fixture
# import sets ignore_links=True.
#
# Custom Fields are NOT a fixture any more - they are declared in
# sadc_custom/custom_fields.py and created by make_custom_fields() on
# after_install / after_migrate. One missing dependency doctype used to make
# Frappe skip the whole custom_field.json and leave the site half installed.
#
# The Role "Proforma Invoice Creator" is intentionally NOT a fixture: fixture sync
# deletes and re-inserts documents, which would drop existing Has Role assignments.
# It is created by sadc_custom.install / permissions.ensure_role instead.
# ---------------------------------------------------------------------------
fixtures = [
	{
		"dt": "Workflow State",
		"filters": [
			[
				"name",
				"in",
				["Draft", "Pending", "Reviewed", "Approved", "Rejected", "Cancelled"],
			]
		],
	},
	{
		"dt": "Workflow Action Master",
		"filters": [
			["name", "in", ["Send for Approval", "Review", "Approve", "Reject"]]
		],
	},
	{
		"dt": "Property Setter",
		"filters": [["module", "=", "SADC Custom"]],
	},
	{
		"dt": "Workflow",
		"filters": [
			[
				"name",
				"in",
				[
					"Proforma Invoice New WorkFlow",
					"Sales Invoice Workflow",
					"Proforma Workflow",
				],
			]
		],
	},
	{
		"dt": "Notification",
		"filters": [
			[
				"name",
				"in",
				[
					"Proforma Email Notficaiton",
					"Proforma Email Notification",
					"Proforma System Notification",
					"Sales Invoice Email Notification",
					"Sales Invoice Notification",
				],
			]
		],
	},
	{
		"dt": "Print Format",
		"filters": [["module", "=", "SADC Custom"]],
	},
	{
		"dt": "Client Script",
		"filters": [["module", "=", "SADC Custom"]],
	},
]
