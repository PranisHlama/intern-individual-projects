from collections import defaultdict

from odoo import _, fields, models
from odoo.exceptions import UserError

from ..services.contribution import (
    build_reconciliation_warnings,
    calculate_pair_contributions,
    rollup_contributions,
)
from ..services.management_insight import build_management_insight
from .expression_dependencies import resolve_kpi_attribution


class MisReportInstance(models.Model):
    _inherit = "mis.report.instance"

    def get_change_analysis_options(self):
        self.ensure_one()
        default_periods = self._get_change_analysis_periods(None)
        periods = self.period_ids.filtered(
            lambda period: (
                period.source in ("actuals", "actuals_alt")
                and period.date_from
                and period.date_to
            )
        ).sorted(key=lambda period: (period.sequence, period.id))
        kpis = []
        for kpi in self.report_id.kpi_ids:
            attribution = resolve_kpi_attribution(self.report_id, kpi.name)
            if attribution["source_model"] != "purchase.order":
                continue
            if attribution["kind"] == "amount":
                if (
                    attribution["field"] != "amount_total"
                    or attribution["aggregate"] != "sum"
                ):
                    continue
                dimensions = ["vendor", "product"]
            elif attribution["kind"] == "count":
                dimensions = ["vendor"]
            else:
                continue
            kpis.append(
                {
                    "name": kpi.name,
                    "label": kpi.description or kpi.name,
                    "kind": attribution["kind"],
                    "dimensions": dimensions,
                }
            )
        return {
            "kpis": kpis,
            "periods": [
                self._change_analysis_period_payload(period) for period in periods
            ],
            "selected_period_ids": [period.id for period in default_periods],
        }

    def action_open_change_analysis(self):
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "tag": "mis_builder_change_analysis.change_analysis_dialog",
            "params": {"res_id": self.id},
        }

    def get_change_analysis_data(self, kpi_name, dimension, period_ids=None):
        """Return contribution values; delta_ratio and share are fractions."""
        self.ensure_one()
        attribution, query = self._get_change_analysis_attribution(kpi_name, dimension)
        periods = self._get_change_analysis_periods(period_ids)
        if attribution["kind"] == "count":
            result = self._get_change_analysis_count_data(
                kpi_name, dimension, periods, query
            )
        else:
            result = self._get_change_analysis_amount_data(
                kpi_name, dimension, periods, query
            )
        kpi = self.report_id.kpi_ids.sudo().filtered(
            lambda record: record.name == kpi_name
        )
        kpi_label = (
            kpi[0].description if len(kpi) == 1 and kpi[0].description else kpi_name
        )
        result["management_insight"] = build_management_insight(
            result, kpi_label
        )
        return result

    def _get_change_analysis_attribution(self, kpi_name, dimension):
        self.ensure_one()
        if dimension not in ("vendor", "product"):
            raise UserError(_("Dimension must be 'vendor' or 'product'."))

        attribution = resolve_kpi_attribution(self.report_id, kpi_name)
        if attribution["kind"] not in ("amount", "count"):
            raise UserError(
                attribution["reason"] or _("This KPI is not supported for change analysis.")
            )
        if attribution["source_model"] != "purchase.order":
            raise UserError(
                attribution["reason"]
                or _("Only purchase order KPIs support change analysis.")
            )
        if attribution["kind"] == "amount":
            if (
                attribution["field"] != "amount_total"
                or attribution["aggregate"] != "sum"
            ):
                raise UserError(
                    attribution["reason"]
                    or _("Only summed purchase order amount_total is supported for change analysis.")
                )
        elif dimension != "vendor":
            raise UserError(_("Count KPIs only support vendor analysis."))

        query = self.report_id.query_ids.sudo().filtered(
            lambda record: record.name == attribution["query"]
        )
        if len(query) != 1:
            raise UserError(_("The KPI's source query is unavailable."))
        return attribution, query[0]

    def action_open_change_analysis_records(
        self, kpi_name, dimension, group_id, period_id
    ):
        self.ensure_one()
        attribution, query = self._get_change_analysis_attribution(kpi_name, dimension)
        period = self.period_ids.filtered(lambda item: item.id == period_id)
        if len(period) != 1:
            raise UserError(_("The period must belong to this report instance."))
        period = period[0]
        if period.source not in ("actuals", "actuals_alt"):
            raise UserError(
                _("The period must be actuals or alternative actuals.")
            )
        if not period.date_from or not period.date_to:
            raise UserError(_("The period must have valid start and end dates."))

        order_domain = self.report_id._get_query_domain(
            query,
            period.date_from,
            period.date_to,
            period._get_additional_query_filter,
        )
        if attribution["kind"] == "count":
            model_name = "purchase.order"
            domain = list(order_domain) + [("partner_id", "=", group_id)]
            group_model = self.env["res.partner"]
        else:
            model_name = "purchase.order.line"
            field_name = "partner_id" if dimension == "vendor" else "product_id"
            domain = [
                ("order_id", "any", order_domain),
                ("display_type", "=", False),
                (field_name, "=", group_id),
            ]
            group_model = (
                self.env["res.partner"]
                if dimension == "vendor"
                else self.env["product.product"]
            )

        if group_id:
            group_record = group_model.browse(group_id).exists()
            if not group_record:
                raise UserError(_("The selected group does not exist."))
            group_label = group_record.display_name
        else:
            group_label = "(none)"
        kpi = self.report_id.kpi_ids.sudo().filtered(
            lambda record: record.name == kpi_name
        )
        kpi_label = kpi[0].description if len(kpi) == 1 else kpi_name
        action = {
            "type": "ir.actions.act_window",
            "name": "%s - %s - %s"
            % (kpi_label, group_label, period.name),
            "res_model": model_name,
            "view_mode": "list,form",
            "domain": domain,
            "target": "current",
        }
        if model_name == "purchase.order.line":
            action["views"] = [
                (
                    self.env.ref(
                        "mis_builder_change_analysis."
                        "purchase_order_line_change_analysis_list"
                    ).id,
                    "list",
                ),
                (False, "form"),
            ]
        return action

    def _get_change_analysis_periods(self, period_ids):
        self.ensure_one()
        eligible = self.period_ids.filtered(
            lambda period: period.source in ("actuals", "actuals_alt")
        ).sorted(key=lambda period: (period.sequence, period.id))
        if period_ids is None:
            if len(eligible) < 2:
                raise UserError(
                    _("Change analysis requires at least two actuals periods.")
                )
            periods = list(eligible[:2])
        else:
            if (
                not isinstance(period_ids, (list, tuple))
                or len(period_ids) != 2
                or len(set(period_ids)) != 2
            ):
                raise UserError(_("Exactly two distinct period IDs are required."))
            periods_by_id = {period.id: period for period in self.period_ids}
            if any(period_id not in periods_by_id for period_id in period_ids):
                raise UserError(
                    _("Both periods must belong to this report instance.")
                )
            periods = [periods_by_id[period_id] for period_id in period_ids]

        if any(
            period.source not in ("actuals", "actuals_alt") for period in periods
        ):
            raise UserError(
                _("Both periods must be actuals or alternative actuals.")
            )
        if any(not period.date_from or not period.date_to for period in periods):
            raise UserError(_("Both periods must have valid start and end dates."))
        return periods

    def _get_change_analysis_amount_data(self, kpi_name, dimension, periods, query):
        pair_values = defaultdict(
            lambda: {"q0": 0.0, "a0": 0.0, "q1": 0.0, "a1": 0.0}
        )
        pair_units = defaultdict(set)
        all_currencies = set()
        reconciliation = []
        line_model = self.env["purchase.order.line"]
        report = self.report_id

        for period_index, period in enumerate(periods):
            order_domain = report._get_query_domain(
                query,
                period.date_from,
                period.date_to,
                period._get_additional_query_filter,
            )
            line_domain = [
                ("order_id", "any", order_domain),
                ("display_type", "=", False),
            ]
            grouped_lines = line_model._read_group(
                line_domain,
                groupby=["partner_id", "product_id", "uom_id"],
                aggregates=["product_qty:sum", "price_total:sum"],
            )
            line_total = 0.0
            for vendor, product, uom, quantity, amount in grouped_lines:
                vendor_id = vendor.id if vendor else False
                product_id = product.id if product else False
                uom_id = uom.id if uom else False
                key = (vendor_id, product_id, uom_id)
                pair_units[(vendor_id, product_id)].add(uom_id)
                values = pair_values[key]
                quantity_key = "q0" if period_index == 0 else "q1"
                amount_key = "a0" if period_index == 0 else "a1"
                values[quantity_key] += quantity or 0.0
                values[amount_key] += amount or 0.0
                line_total += amount or 0.0

            currency_groups = line_model._read_group(
                line_domain,
                groupby=["currency_id"],
                aggregates=["__count"],
            )
            all_currencies.update(
                currency.id for currency, _count in currency_groups if currency
            )
            purchase_totals = self.env["purchase.order"]._read_group(
                order_domain,
                aggregates=["amount_total:sum"],
            )
            kpi_value = purchase_totals[0][0] if purchase_totals else 0.0
            kpi_value = kpi_value or 0.0
            reconciliation.append(
                {
                    "period_id": period.id,
                    "period_name": period.name,
                    "kpi_value": kpi_value,
                    "line_total": line_total,
                    "matches": abs(kpi_value - line_total) <= 0.005,
                }
            )

        if any(len(units) > 1 for units in pair_units.values()):
            raise UserError(_("mixed units of measure are not supported"))

        pair_rows = calculate_pair_contributions(pair_values)
        vendor_ids = {row["vendor_id"] for row in pair_rows if row["vendor_id"]}
        product_ids = {row["product_id"] for row in pair_rows if row["product_id"]}
        vendors = self.env["res.partner"].browse(list(vendor_ids))
        products = self.env["product.product"].browse(list(product_ids))
        vendor_labels = {record.id: record.display_name for record in vendors}
        product_labels = {record.id: record.display_name for record in products}
        labels, child_labels = (
            (vendor_labels, product_labels)
            if dimension == "vendor"
            else (product_labels, vendor_labels)
        )
        result = rollup_contributions(
            pair_rows, dimension, labels, child_labels
        )
        result["warnings"] = (
            ["mixed currencies: amounts are not converted"]
            if len(all_currencies) > 1
            else []
        )
        result["warnings"].extend(
            build_reconciliation_warnings(reconciliation)
        )
        return {
            "kpi_name": kpi_name,
            "kind": "amount",
            "dimension": dimension,
            "periods": [self._change_analysis_period_payload(period) for period in periods],
            "rows": result["rows"],
            "total": result["total"],
            "warnings": result["warnings"],
            "reconciliation": reconciliation,
        }

    def _get_change_analysis_count_data(self, kpi_name, dimension, periods, query):
        partner_counts = defaultdict(lambda: {"count0": 0, "count1": 0})
        reconciliation = []
        report = self.report_id

        for period_index, period in enumerate(periods):
            order_domain = report._get_query_domain(
                query,
                period.date_from,
                period.date_to,
                period._get_additional_query_filter,
            )
            groups = self.env["purchase.order"]._read_group(
                order_domain,
                groupby=["partner_id"],
                aggregates=["__count"],
            )
            grouped_count = 0
            for partner, order_count in groups:
                key = "count0" if period_index == 0 else "count1"
                partner_id = partner.id if partner else False
                partner_counts[partner_id][key] += order_count
                grouped_count += order_count
            purchase_counts = self.env["purchase.order"]._read_group(
                order_domain,
                aggregates=["__count"],
            )
            kpi_value = purchase_counts[0][0] if purchase_counts else 0
            kpi_value = kpi_value or 0
            reconciliation.append(
                {
                    "period_id": period.id,
                    "period_name": period.name,
                    "kpi_value": kpi_value,
                    "grouped_count": grouped_count,
                    "matches": abs(kpi_value - grouped_count) <= 0.005,
                }
            )

        total0 = sum(values["count0"] for values in partner_counts.values())
        total1 = sum(values["count1"] for values in partner_counts.values())
        delta = total1 - total0
        total_delta_zero = delta == 0
        partners = self.env["res.partner"].browse(
            [partner_id for partner_id in partner_counts if partner_id]
        )
        labels = {partner.id: partner.display_name for partner in partners}
        labels[False] = "(none)"
        rows = []
        for partner_id, values in partner_counts.items():
            row_delta = values["count1"] - values["count0"]
            status = (
                "new"
                if not values["count0"] and values["count1"]
                else "lost"
                if values["count0"] and not values["count1"]
                else "continuing"
            )
            rows.append(
                {
                    "vendor_id": partner_id,
                    "label": labels[partner_id],
                    **values,
                    "delta": row_delta,
                    "share": None if total_delta_zero else row_delta / delta,
                    "status": status,
                    "children": [],
                }
            )
        rows.sort(
            key=lambda row: (
                -abs(row["delta"]),
                row["label"].casefold(),
                str(row["vendor_id"]),
            )
        )
        total = {
            "value0": total0,
            "value1": total1,
            "delta": delta,
            "delta_ratio": delta / total0 if total0 else None,
            "total_delta_zero": total_delta_zero,
        }
        warnings = build_reconciliation_warnings(reconciliation)
        return {
            "kpi_name": kpi_name,
            "kind": "count",
            "dimension": dimension,
            "periods": [self._change_analysis_period_payload(period) for period in periods],
            "rows": rows,
            "total": total,
            "warnings": warnings,
            "reconciliation": reconciliation,
        }

    @staticmethod
    def _change_analysis_period_payload(period):
        return {
            "id": period.id,
            "name": period.name,
            "date_from": fields.Date.to_string(period.date_from),
            "date_to": fields.Date.to_string(period.date_to),
        }
