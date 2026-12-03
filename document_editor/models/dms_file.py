import jwt
import requests

from odoo import fields, models
from odoo.exceptions import UserError


class DmsFile(models.Model):
    _inherit = "dms.file"

    # ONLYOFFICE co-editing session: everyone opening the file must get the
    # same document key until the last editor leaves, even after a forcesave
    # changes the checksum. `onlyoffice_checksum` is the content the session
    # last synced with Odoo; a different checksum means the file changed
    # outside the session, which then no longer applies.
    onlyoffice_key = fields.Char(copy=False, readonly=True)
    onlyoffice_checksum = fields.Char(copy=False, readonly=True)

    def _onlyoffice_session_active(self):
        self.ensure_one()
        return bool(
            self.onlyoffice_key and self.onlyoffice_checksum == self.checksum
        )

    def _onlyoffice_session_key(self):
        """Return the active session key, starting a session if needed."""
        self.ensure_one()
        if not self._onlyoffice_session_active():
            self.sudo().write(
                {
                    "onlyoffice_key": f"dms-{self.id}-{self.checksum}",
                    "onlyoffice_checksum": self.checksum,
                }
            )
        return self.onlyoffice_key

    def _onlyoffice_session_open(self):
        """Whether an ONLYOFFICE session is really still open, asking
        ONLYOFFICE itself: it does not always send the closing callback,
        which would otherwise leave the file blocked forever."""
        self.ensure_one()
        if not self._onlyoffice_session_active():
            return False

        params = self.env["ir.config_parameter"].sudo()
        server = (
            params.get_str("document_editor.onlyoffice_internal_url")
            or params.get_str("document_editor.onlyoffice_url")
        ).rstrip("/")
        body = {"c": "info", "key": self.onlyoffice_key}
        token = jwt.encode(
            body,
            params.get_str("document_editor.onlyoffice_jwt_secret"),
            algorithm="HS256",
        )
        try:
            result = requests.post(
                f"{server}/coauthoring/CommandService.ashx",
                json={**body, "token": token},
                headers={"Authorization": f"Bearer {token}"},
                # Short: ONLYOFFICE answers `info` for a live key only after
                # calling back into Odoo, which a single busy worker can't serve.
                timeout=3,
            ).json()
        except (requests.RequestException, ValueError):
            # Unreachable: keep blocking, its pending save could overwrite edits.
            return True

        # Error 1 means the key is unknown. A successful info response with
        # no users also means nobody is editing: ONLYOFFICE can retain a
        # cached document key after the last editor has left.
        if result.get("error") == 1 or (
            result.get("error") == 0 and result.get("users") == []
        ):
            self.sudo().write({"onlyoffice_key": False, "onlyoffice_checksum": False})
            return False
        return True

    def lock(self):
        # ONLYOFFICE saves for all co-editors; a lock would block those saves.
        if any(record._onlyoffice_session_open() for record in self):
            raise UserError(
                self.env._(
                    "This document is open in ONLYOFFICE, or ONLYOFFICE is "
                    "still saving it after being closed (up to about 30 "
                    "seconds). Close it there and try again shortly."
                )
            )
        return super().lock()

    # Type, permission and lock checks happen in the open routes.
    def action_open_onlyoffice(self):
        return self._open_editor_url("dms")

    def action_open_browser_editor(self):
        return self._open_editor_url("browser")

    def _open_editor_url(self, editor):
        self.ensure_one()
        return {
            "type": "ir.actions.act_url",
            "url": f"/document_editor/{editor}/open/{self.id}",
            "target": "self",
        }
