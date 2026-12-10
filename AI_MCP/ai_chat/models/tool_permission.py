from odoo import api, fields, models
from odoo.exceptions import ValidationError


class ToolPermission(models.Model):
    _name = "ai_chat.tool_permission"
    _description = "MCP Tool Permission Mapping"
    _order = "name"

    name = fields.Char(string="Tool Name", required=True, index=True)
    description = fields.Text(string="Description")
    group_ids = fields.Many2many(
        "res.groups",
        string="Required Groups",
        help=(
            "User must have at least one of these groups to invoke the tool. "
            "Implied groups are respected automatically."
        ),
    )
    active = fields.Boolean(default=True)

    _sql_constraints = [
        (
            "unique_tool_name",
            "unique(name)",
            "Tool name must be unique",
        ),
    ]

    @api.constrains("name")
    def _check_name_not_empty(self):
        for record in self:
            if not record.name or not record.name.strip():
                raise ValidationError("Tool name cannot be empty")

    @api.model
    def get_required_group_xmlids(self, tool_name: str) -> list[str]:
        record = self.search([
            ("name", "=", tool_name),
            ("active", "=", True),
        ], limit=1)

        if not record:
            return []

        xmlids = []
        for group in record.group_ids:
            ext = group.get_external_id().get(group.id)
            if ext:
                xmlids.append(ext)

        return xmlids
