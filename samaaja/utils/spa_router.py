"""Decides, for each request, whether Vue or Frappe should answer."""

import json
import os

import frappe
import werkzeug.routing.exceptions
from frappe.website.page_renderers.document_page import DocumentPage
from frappe.website.page_renderers.list_renderer import ListPage
from frappe.website.page_renderers.print_page import PrintPage
from frappe.website.page_renderers.static_page import StaticPage
from frappe.website.page_renderers.template_page import TemplatePage
from frappe.website.page_renderers.web_form import WebFormPage
from frappe.website.path_resolver import PathResolver, resolve_path

RENDERERS = (StaticPage, WebFormPage, DocumentPage, TemplatePage, PrintPage, ListPage)


def vue_config():
    """The route list written by the frontend build."""
    path = os.path.join(frappe.get_app_path("samaaja"), "vue_routes.json")
    if not os.path.exists(path):
        frappe.throw(
            "vue_routes.json is missing. Run `bench build --app samaaja` "
            "before starting the site."
        )
    with open(path) as f:
        return json.load(f)


def vue_routes():
    return set(frappe.cache.get_value(
        "samaaja_vue_routes", lambda: vue_config()["routes"]
    ))


def web_app_enabled():
    """Whether this site serves the Samaaja Vue app (Samaaja Settings).

    Sites that use Samaaja only as a backend for other apps turn this off, so
    their addresses (/, /login, ...) go back to Frappe. A site that has not
    stored the setting yet (new code, migrate not yet run) counts as on, so
    existing Samaaja sites keep their UI.

    Read straight from tabSingles on purpose: loading the Settings document
    turns a missing Check into 0, which would switch the UI off on every
    existing site until the patch ran. This runs only for web pages, not API
    calls, and is a single indexed lookup.
    """
    row = frappe.db.sql(
        "select value from `tabSingles` where doctype=%s and field=%s",
        ("Samaaja Settings", "enable_web_app"),
    )
    return not row or bool(frappe.utils.cint(row[0][0]))


def frappe_default_path(path):
    """Resolve an address exactly as Frappe does when no app overrides it."""
    try:
        endpoint = resolve_path(path)
    except werkzeug.routing.exceptions.RequestRedirect as e:
        # Frappe turns this into a redirect response itself when no resolver
        # hook is set; from inside a hook, frappe.Redirect does the same.
        frappe.flags.redirect_location = e.new_url
        raise frappe.Redirect(e.code)

    # "index" is Samaaja's own www/index.html - the Vue app. Samaaja's install
    # makes it the site's home page (Website Settings), so with the web app off
    # it must not be served; use the home page Frappe falls back to when none
    # is set instead.
    if endpoint == "index":
        if frappe.session.user == "Guest":
            return "login"
        if frappe.session.data.user_type == "System User":
            return "desk"
        return "me"
    return endpoint


def resolve_spa_path(path):
    # 0. Web app switched off for this site: step aside entirely.
    if not web_app_enabled():
        return frappe_default_path(path)

    top = path.strip("/ ").split("/")[0]

    # 1. Vue's own screens always win.
    if top in vue_routes():
        return "index"

    # 2. Let Frappe work out what this address means.
    try:
        endpoint = resolve_path(path)
    except werkzeug.routing.exceptions.RequestRedirect:
        return "index"

    # 3. Does Frappe actually have a real page here?
    for renderer_cls in (*PathResolver.get_custom_page_renderers(), *RENDERERS):
        if renderer_cls(endpoint, None).can_render():
            return endpoint

    # 4. Nobody has this address - show Vue's "not found" screen.
    return "index"
