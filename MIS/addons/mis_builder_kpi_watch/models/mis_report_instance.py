from math import isfinite

from odoo import _, fields, models

from odoo.addons.mis_builder.models.accounting_none import AccountingNone


def _as_number(value):
    """MIS Builder cells may hold AccountingNone, None or an error object."""
    if value is None or value is AccountingNone or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)) and isfinite(value):
        return float(value)
    return None


class MisReportInstance(models.Model):
    _inherit = "mis.report.instance"

    kpi_watch_ids = fields.One2many(
        "mis.report.kpi.watch", "instance_id", string="Target Alerts"
    )
    kpi_watch_count = fields.Integer(compute="_compute_kpi_watch_count")

    def _compute_kpi_watch_count(self):
        for instance in self:
            instance.kpi_watch_count = len(instance.kpi_watch_ids)

    def action_open_kpi_watch(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Target Alerts - %s", self.name),
            "res_model": "mis.report.kpi.watch",
            "view_mode": "list,form",
            "domain": [("instance_id", "=", self.id)],
            "context": {"default_instance_id": self.id},
        }

    def _get_kpi_watch_period(self):
        """The period whose values are checked.

        The same choice as Change Analysis: of the first two actuals periods
        (ordered by sequence), the second one is the 'current' period. With a
        single actuals period, that period is used.
        """
        self.ensure_one()
        periods = self.period_ids.filtered(
            lambda period: period.source in ("actuals", "actuals_alt")
        ).sorted(key=lambda period: (period.sequence, period.id))
        if len(periods) >= 2:
            return periods[1]
        return periods[:1]

    def _get_kpi_watch_values(self, kpis):
        """Return (period, {kpi id: value or None}) for the checked period.

        The values come from MIS Builder's own KPI matrix, the same calculation
        as the report preview, so a watch always agrees with the report.
        """
        self.ensure_one()
        period = self._get_kpi_watch_period()
        values = dict.fromkeys(kpis.ids)
        if not period:
            return period, values

        matrix = self._compute_matrix()
        column = next(
            (col for col in matrix.iter_cols() if col.key == period.id), None
        )
        if column is None:
            return period, values
        subcols = list(column.iter_subcols())
        if not subcols:
            return period, values

        for row in matrix.iter_rows():
            # Skip account detail rows; only the KPI's own row holds its value.
            if row.account_id or row.kpi.id not in values:
                continue
            cell = subcols[0].get_cell_for_row(row)
            values[row.kpi.id] = _as_number(cell.val if cell else None)
        return period, values
