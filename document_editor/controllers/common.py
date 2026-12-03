"""Helpers shared by the ONLYOFFICE and browser editor controllers."""

import base64
import json
import os

from odoo.http import request

STATIC_SRC = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static", "src")

OOXML = "application/vnd.openxmlformats-officedocument."

# Content type served for each editable extension.
MIMETYPES = {
    "docx": OOXML + "wordprocessingml.document",
    "xlsx": OOXML + "spreadsheetml.sheet",
    "pptx": OOXML + "presentationml.presentation",
    "pdf": "application/pdf",
    "csv": "text/csv; charset=utf-8",
    "md": "text/markdown; charset=utf-8",
}


def asset_version():
    """Changes whenever an editor JS/CSS file changes. Odoo lets browsers
    cache static files for a week, so the editor URLs carry this as ?v= to
    stop a browser from mixing a new page with old cached scripts."""
    return str(max(
        int(entry.stat().st_mtime)
        for folder in ("js", "css")
        for entry in os.scandir(os.path.join(STATIC_SRC, folder))
    ))


def get_param(key):
    """System parameter value, or False when it is not set."""
    return request.env["ir.config_parameter"].sudo().get_str(key) or False


def get_file_binary(dms_file):
    """DMS file content as raw bytes."""
    content = dms_file.content

    if not content:
        return b""

    if isinstance(content, str):
        return base64.b64decode(content)

    return bytes(content)


def json_response(data, status=200):
    return request.make_response(
        json.dumps(data),
        headers=[("Content-Type", "application/json")],
        status=status,
    )


def text_response(message, status):
    return request.make_response(
        message,
        headers=[("Content-Type", "text/plain; charset=utf-8")],
        status=status,
    )
