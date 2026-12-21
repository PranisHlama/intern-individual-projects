from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from ..services.watch_rules import (
    OFF_TRACK,
    WATCH,
    compute_watch_status,
    deviation_ratio,
    should_alert,
)

STATUS_SELECTION = [
    ("no_data", "No data"),
    ("on_track", "On track"),
    ("watch", "At risk"),
    ("off_track", "Off track"),
]


class MisReportKpiWatch(models.Model):
    """One KPI of one MIS report, compared with a target.

    The value is never stored by MIS Builder itself (KPIs are calculated when a
    report is opened). A check calculates the report with MIS Builder's own
    code, keeps the KPI value here, sets a status and, when the KPI becomes off
    track, gives the responsible user a To-Do with the Change Analysis
    explanation.
    """

    _name = "mis.report.kpi.watch"
    _description = "MIS Target Alert"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "instance_id, sequence, id"

    name = fields.Char(compute="_compute_name", store=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    instance_id = fields.Many2one(
        "mis.report.instance",
        string="MIS Report",
        required=True,
        ondelete="cascade",
        domain=[("temporary", "=", False)],
    )
    report_id = fields.Many2one(related="instance_id.report_id")
    kpi_id = fields.Many2one(
        "mis.report.kpi",
        string="KPI",
        required=True,
        ondelete="cascade",
        domain="[('report_id', '=', report_id), ('multi', '=', False)]",
    )
    target = fields.Float(required=True, tracking=True)
    direction = fields.Selection(
        [("lower", "Lower is better"), ("higher", "Higher is better")],
        required=True,
        default="lower",
        tracking=True,
    )
    tolerance_pct = fields.Float(
        string="Tolerance (%)",
        default=10.0,
        tracking=True,
        help="Size of the amber 'At risk' band beyond the target, as a percentage "
        "of the target. Beyond this band the KPI is 'Off track'.",
    )
    user_id = fields.Many2one(
        "res.users",
        string="Responsible",
        required=True,
        default=lambda self: self.env.user,
        tracking=True,
    )
    status = fields.Selection(
        STATUS_SELECTION,
        default="no_data",
        required=True,
        readonly=True,
        copy=False,
        tracking=True,
    )
    value = fields.Float(string="Current value", readonly=True, copy=False)
    deviation_pct = fields.Float(
        string="Deviation from target (%)", readonly=True, copy=False
    )
    period_name = fields.Char(string="Checked period", readonly=True, copy=False)
    last_check = fields.Datetime(readonly=True, copy=False)
    status_since = fields.Datetime(readonly=True, copy=False)
    explanation = fields.Text(readonly=True, copy=False)

    _unique_kpi_per_report = models.Constraint(
        "UNIQUE(instance_id, kpi_id)",
        "This KPI is already watched on this MIS report.",
    )

    @api.depends("kpi_id.description", "kpi_id.name", "instance_id.name")
    def _compute_name(self):
        for watch in self:
            kpi_label = watch.kpi_id.description or watch.kpi_id.name or ""
            watch.name = f"{kpi_label} - {watch.instance_id.name or ''}"

    @api.constrains("instance_id", "kpi_id")
    def _check_kpi_belongs_to_report(self):
        for watch in self:
            if watch.kpi_id.report_id != watch.instance_id.report_id:
                raise ValidationError(
                    _("The KPI must belong to the template of the selected MIS report.")
                )
            if watch.kpi_id.multi:
                raise ValidationError(
                    _("KPIs with sub-KPIs cannot be watched, because they have several values.")
                )

    @api.constrains("tolerance_pct")
    def _check_tolerance(self):
        if any(watch.tolerance_pct < 0 for watch in self):
            raise ValidationError(_("The tolerance cannot be negative."))

    @api.onchange("instance_id")
    def _onchange_instance_id(self):
        if self.kpi_id and self.kpi_id.report_id != self.instance_id.report_id:
            self.kpi_id = False

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def action_check(self):
        """'Check now' button: check with the current user's access rights."""
        self._check_watches()
        return True

    def action_open_change_analysis(self):
        self.ensure_one()
        return self.instance_id.action_open_change_analysis()

    @api.model
    def _cron_check_all(self):
        """Daily scheduled check of every active watch.

        The scheduled job is a system task, so it runs with sudo; the results
        stay visible only to users who may read KPI watches.
        """
        self.sudo().search([])._check_watches()

    # ------------------------------------------------------------------
    # Check logic
    # ------------------------------------------------------------------

    def _check_watches(self):
        now = fields.Datetime.now()
        for instance, watches in self.grouped("instance_id").items():
            try:
                period, values = instance._get_kpi_watch_values(watches.kpi_id)
            except AccessError as error:
                raise UserError(
                    _(
                        "You are not allowed to read all data used by the report "
                        "'%(report)s', so its KPIs cannot be checked.\n\n%(error)s",
                        report=instance.name,
                        error=error,
                    )
                ) from error
            for watch in watches:
                watch._apply_check(period, values.get(watch.kpi_id.id), now)

    def _apply_check(self, period, value, now):
        self.ensure_one()
        old_status = self.status
        new_status = compute_watch_status(
            value, self.target, self.direction, self.tolerance_pct
        )
        ratio = deviation_ratio(value, self.target)

        explanation = False
        if new_status in (WATCH, OFF_TRACK):
            explanation = self._build_explanation(period, value, ratio, new_status)

        vals = {
            "status": new_status,
            "value": value or 0.0,
            "deviation_pct": ratio * 100 if ratio is not None else 0.0,
            "period_name": period.name if period else False,
            "last_check": now,
            "explanation": explanation,
        }
        if new_status != old_status:
            vals["status_since"] = now
        self.write(vals)

        if should_alert(old_status, new_status):
            self._schedule_off_track_activity(explanation)

    def _schedule_off_track_activity(self, explanation):
        self.ensure_one()
        lines = (explanation or "").splitlines()
        note = Markup("<br/>").join(escape(line) for line in lines)
        self.activity_schedule(
            "mail.mail_activity_data_todo",
            user_id=self.user_id.id,
            summary=_("Target missed: %s", self._kpi_label()),
            note=note,
        )

    def _kpi_label(self):
        return self.kpi_id.description or self.kpi_id.name

    def _build_explanation(self, period, value, ratio, status):
        """Plain-text explanation used in the form and in the To-Do."""
        self.ensure_one()
        status_label = dict(STATUS_SELECTION)[status]
        side = _("above") if value > self.target else _("below")
        if ratio is None:
            first = _(
                "%(kpi)s is %(value)s in %(period)s, %(side)s the target of "
                "%(target)s (%(status)s).",
                kpi=self._kpi_label(),
                value=f"{value:,.2f}",
                period=period.name if period else "",
                side=side,
                target=f"{self.target:,.2f}",
                status=status_label,
            )
        else:
            first = _(
                "%(kpi)s is %(value)s in %(period)s, %(pct)s%% %(side)s the target "
                "of %(target)s (%(status)s).",
                kpi=self._kpi_label(),
                value=f"{value:,.2f}",
                period=period.name if period else "",
                pct=f"{abs(ratio) * 100:,.1f}",
                side=side,
                target=f"{self.target:,.2f}",
                status=status_label,
            )
        return "\n".join([first, *self._get_change_analysis_lines()])

    def _get_change_analysis_lines(self):
        """Reuse Change Analysis to say why the KPI changed, when it can."""
        self.ensure_one()
        instance = self.instance_id
        try:
            options = instance.get_change_analysis_options()
            supported = {kpi["name"] for kpi in options["kpis"]}
            if self.kpi_id.name not in supported:
                return [
                    _("Change Analysis does not support this KPI, so no explanation is attached.")
                ]
            data = instance.get_change_analysis_data(self.kpi_id.name, "vendor")
        except (UserError, AccessError) as error:
            return [_("Change Analysis could not explain this change: %s", error)]

        insight = data.get("management_insight") or {}
        periods = data.get("periods") or []
        lines = []
        if len(periods) == 2:
            lines.append(
                _(
                    "Compared with %(previous)s: %(summary)s",
                    previous=periods[0]["name"],
                    summary=insight.get("summary") or "",
                )
            )
        elif insight.get("summary"):
            lines.append(insight["summary"])
        if insight.get("recommended_action"):
            lines.append(
                _("Suggested action: %s", insight["recommended_action"])
            )
        return lines
