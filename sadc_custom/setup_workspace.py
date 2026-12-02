# Copyright (c) 2026, SADC
# License: MIT. See LICENSE
"""Home workspace tweak: a "Proforma Invoice" shortcut (list of Sales Order) and the SADC
layout. The Home workspace ships inside ERPNext core, which was edited directly before;
this re-applies the same change after every migrate (idempotent)."""

import json
import os

import frappe

_DATA = os.path.join(os.path.dirname(__file__), "data", "home_workspace_content.json")


def ensure_home_shortcut():
	if not frappe.db.exists("Workspace", "Home"):
		return
	with open(_DATA, encoding="utf-8") as f:
		data = json.load(f)

	ws = frappe.get_doc("Workspace", "Home")
	changed = False

	label = data["shortcut"]["label"]
	if not any(row.label == label for row in ws.shortcuts):
		ws.append("shortcuts", data["shortcut"])
		changed = True

	if ws.content != data["content"]:
		ws.content = data["content"]
		changed = True

	if changed:
		ws.flags.ignore_permissions = True
		ws.save()
		frappe.db.commit()
