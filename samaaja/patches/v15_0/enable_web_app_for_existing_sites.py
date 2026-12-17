# Samaaja Settings gained "Serve Samaaja Web App". Existing sites already serve
# the web app, so store it as on for them - otherwise the new checkbox would
# show unticked, and saving Settings once would quietly switch the UI off.
import frappe


def execute():
    already_set = frappe.db.sql(
        "select 1 from `tabSingles` where doctype=%s and field=%s",
        ("Samaaja Settings", "enable_web_app"),
    )
    if not already_set:
        frappe.db.set_single_value("Samaaja Settings", "enable_web_app", 1)
