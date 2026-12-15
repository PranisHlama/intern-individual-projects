from collections import OrderedDict

from odoo import models


class MisReportInstance(models.Model):
    _inherit = "mis.report.instance"

    def _compute_matrix(self):
        """Add one automatic comparison column to a two-or-more-period report.

        MIS Builder's ``declare_comparison`` is deliberately reused here: it
        applies each KPI's configured ``compare_method`` and uses the standard
        style/number-format pipeline for HTML, PDF, and XLSX output.
        """
        self.ensure_one()
        matrix = super()._compute_matrix()

        # Only dated data columns are candidates.  Explicit comparison and sum
        # columns are derived values, not the two report periods to compare.
        source_periods = self.period_ids.filtered(
            lambda period: period.source in ("actuals", "actuals_alt")
        )
        if not self.comparison_mode or len(source_periods) < 2:
            return matrix

        previous_period, current_period = source_periods[:2]
        existing_comparison = self.period_ids.filtered(
            lambda period: (
                period.source == "cmpcol"
                and period.source_cmpcol_from_id == previous_period
                and period.source_cmpcol_to_id == current_period
            )
        )
        if existing_comparison:
            # A user-configured Compare columns period takes precedence.
            return matrix

        # KpiMatrix cell identifiers expect an integer period key.  A negative,
        # deterministic key cannot collide with persistent Odoo record IDs.  It
        # also marks these generated cells as non-annotatable in ``compute``.
        variance_key = -current_period.id
        matrix.declare_comparison(
            variance_key,
            current_period.id,
            previous_period.id,
            self.env._("Variance %"),
        )

        # declare_comparison reserves its slot at the end.  Rebuild the ordered
        # mapping so the generated column follows the two source periods, while
        # preserving every other MIS Builder column in its original order.
        reordered_columns = OrderedDict()
        for key, column in matrix._cols.items():
            if key == variance_key:
                continue
            reordered_columns[key] = column
            if key == current_period.id:
                reordered_columns[variance_key] = matrix._cols[variance_key]
        matrix._cols = reordered_columns

        # The parent has already resolved normal comparison periods.  Resolve
        # this newly declared comparison with MIS Builder's own percentage/delta
        # logic; a zero baseline is rendered blank by compare_and_render.
        matrix.compute_comparisons()
        return matrix

    def compute(self):
        result = super().compute()
        # Generated negative keys have no real period record, therefore notes
        # cannot be stored for them.  Hide the annotation control for those cells
        # instead of allowing an annotation request that could not be persisted.
        for row in result["body"]:
            for cell in row["cells"]:
                if "#-" in cell.get("cell_id", ""):
                    cell["can_be_annotated"] = False
        return result

    def action_open_variance_charts(self):
        """Open the OWL dialog without leaving the report instance form."""
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "tag": "mis_builder_variance.variance_chart",
            "params": {"res_id": self.id},
        }

    def get_variance_chart_data(self):
        """Return chart-ready values from the same KpiMatrix computation as Preview.

        This deliberately calls ``compute()`` instead of querying accounting or
        stock data itself.  Therefore the charts always use the exact values,
        period rules, and blank-value semantics that MIS Builder renders.
        """
        self.ensure_one()
        source_periods = self.period_ids.filtered(
            lambda period: period.source in ("actuals", "actuals_alt")
        ).sorted(key=lambda period: (period.sequence, period.id))
        if len(source_periods) < 2:
            return {"periods": [], "kpis": []}

        previous_period, current_period = source_periods[:2]
        result = self.compute()

        def get_period_value(cells, period_id):
            # MIS Builder identifies a rendered value cell as line#subline#period#.
            suffix = f"#{period_id}#"
            cell = next(
                (cell for cell in cells if cell.get("cell_id", "").endswith(suffix)),
                None,
            )
            value = cell.get("val") if cell else None
            # Odoo may serialize an empty aggregate as False; Chart.js would
            # plot that as zero, so normalize it to a missing point.
            return None if value is False else value

        kpis = []
        for row in result["body"]:
            cells = row.get("cells", [])
            previous_value = get_period_value(cells, previous_period.id)
            current_value = get_period_value(cells, current_period.id)
            # Rows without both source-period cells are report sections, not KPIs.
            if previous_value is None and current_value is None and not any(
                cell.get("cell_id", "").endswith(
                    (f"#{previous_period.id}#", f"#{current_period.id}#")
                )
                for cell in cells
            ):
                continue
            kpis.append(
                {
                    "name": row["label"],
                    "previous": previous_value,
                    "current": current_value,
                }
            )

        return {
            "periods": [
                {"id": previous_period.id, "name": previous_period.name},
                {"id": current_period.id, "name": current_period.name},
            ],
            "kpis": kpis,
        }
