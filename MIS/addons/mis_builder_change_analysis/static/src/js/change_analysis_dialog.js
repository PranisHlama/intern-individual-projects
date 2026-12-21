/** @odoo-module **/

import { Dialog } from "@web/core/dialog/dialog";
import { registry } from "@web/core/registry";
import { useChart } from "@web/core/utils/chart_hook";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { formatFloat, formatInteger } from "@web/views/fields/formatters";
import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import {
    buildHeadline,
    formatCount,
    formatChangeAnalysisDataLabels,
} from "./change_analysis_utils";

export class ChangeAnalysisChart extends Component {
    static template = "mis_builder_change_analysis.ChangeAnalysisChart";
    props = useProps({ config: t.object() });

    setup() {
        this.chart = useChart(() => this.props.config);
    }
}

export class ChangeAnalysisDialog extends Component {
    static template = "mis_builder_change_analysis.ChangeAnalysisDialog";
    static components = { Dialog, ChangeAnalysisChart };
    props = useProps({ resId: t.number(), close: t.function().optional() });

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = proxy({
            loading: true,
            error: null,
            options: null,
            data: null,
            kpiName: null,
            dimension: "vendor",
            periodIds: [],
            expanded: {},
        });
        onWillStart(async () => {
            try {
                this.state.options = await this.orm.call(
                    "mis.report.instance",
                    "get_change_analysis_options",
                    [[this.props.resId]]
                );
                this.state.periodIds =
                    this.state.options.selected_period_ids ||
                    this.state.options.periods.slice(0, 2).map((period) => period.id);
                if (this.state.options.kpis.length) {
                    this.state.kpiName = this.state.options.kpis[0].name;
                    await this.loadData();
                }
            } catch (error) {
                this.state.error = this.getErrorMessage(error);
            } finally {
                this.state.loading = false;
            }
        });
    }

    get selectedKpi() {
        return this.state.options?.kpis.find(
            (kpi) => kpi.name === this.state.kpiName
        );
    }

    get headline() {
        return buildHeadline(this.state.data, this.selectedKpi?.label || "");
    }

    get managementInsight() {
        return this.state.data?.management_insight;
    }

    get selectedPeriods() {
        const periodsById = new Map(
            (this.state.options?.periods || []).map((period) => [period.id, period])
        );
        return this.state.periodIds.map((id) => periodsById.get(id)).filter(Boolean);
    }

    get isCount() {
        return this.state.data?.kind === "count";
    }

    format(value) {
        return this.isCount
            ? formatInteger(value)
            : formatFloat(value, { digits: [16, 2] });
    }

    formatSigned(value) {
        const absolute = Math.abs(value || 0);
        const formatted = this.isCount
            ? formatInteger(absolute)
            : formatFloat(absolute, { digits: [16, 2] });
        return `${value < 0 ? "-" : "+"}${formatted}`;
    }

    formatSignedPercent(value) {
        const formatted = formatFloat(Math.abs(value) * 100, { digits: [16, 1] });
        return `${value < 0 ? "-" : "+"}${formatted}%`;
    }

    formatShare(value) {
        return value === null
            ? "—"
            : `${value < 0 ? "-" : ""}${formatFloat(Math.abs(value) * 100, { digits: [16, 1] })}%`;
    }

    formatQuantity(value) {
        return formatFloat(value || 0, {
            digits: [16, 2],
            trailingZeros: false,
        });
    }

    formatOptionalPrice(value) {
        return value === null
            ? "—"
            : formatFloat(value, { digits: [16, 2] });
    }

    getErrorMessage(error) {
        return error?.data?.message || error?.message || _t("Unable to load KPI contributions.");
    }

    async loadData() {
        this.state.loading = true;
        this.state.error = null;
        this.state.data = null;
        this.state.expanded = {};
        try {
            const data = await this.orm.call(
                "mis.report.instance",
                "get_change_analysis_data",
                [
                    [this.props.resId],
                    this.state.kpiName,
                    this.state.dimension,
                    this.state.periodIds,
                ]
            );
            this.state.data = formatChangeAnalysisDataLabels(data, this.state.dimension);
        } catch (error) {
            this.state.error = this.getErrorMessage(error);
        } finally {
            this.state.loading = false;
        }
    }

    async onKpiChange(event) {
        this.state.kpiName = event.target.value;
        if (!this.selectedKpi.dimensions.includes(this.state.dimension)) {
            this.state.dimension = "vendor";
        }
        await this.loadData();
    }

    async onPeriodChange(event, periodIndex) {
        const periodId = Number(event.target.value);
        const otherPeriodId = this.state.periodIds[1 - periodIndex];
        if (
            !this.state.options.periods.some((period) => period.id === periodId) ||
            periodId === otherPeriodId
        ) {
            return;
        }
        const periodIds = [...this.state.periodIds];
        periodIds[periodIndex] = periodId;
        this.state.periodIds = periodIds;
        await this.loadData();
    }

    async onDimensionChange(dimension) {
        if (!this.selectedKpi?.dimensions.includes(dimension)) {
            return;
        }
        this.state.dimension = dimension;
        await this.loadData();
    }

    toggleExpanded(row) {
        const key = String(row[`${this.state.dimension}_id`] ?? "none");
        this.state.expanded[key] = !this.state.expanded[key];
    }

    isExpanded(row) {
        const key = String(row[`${this.state.dimension}_id`] ?? "none");
        return Boolean(this.state.expanded[key]);
    }

    getRowKey(row) {
        return String(row[`${this.state.dimension}_id`] ?? "none");
    }

    getChartRows() {
        return (this.state.data?.rows || []).slice(0, 8);
    }

    getChartConfig() {
        const rows = this.getChartRows();
        const format = this.isCount
            ? formatCount
            : (value) => formatFloat(value, { digits: [16, 2] });
        const datasets = this.isCount
            ? [
                  {
                      label: _t("Change"),
                      data: rows.map((row) => row.delta),
                      backgroundColor: "#714B67",
                  },
              ]
            : [
                  {
                      label: _t("Volume"),
                      data: rows.map((row) => row.volume),
                      backgroundColor: "#714B67",
                  },
                  {
                      label: _t("Price"),
                      data: rows.map((row) => row.price),
                      backgroundColor: "#00A09D",
                  },
              ];
        return {
            type: "bar",
            data: {
                labels: rows.map((row) => row.label),
                datasets,
            },
            options: {
                indexAxis: "y",
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { position: "top" },
                    tooltip: {
                        callbacks: {
                            label: (context) =>
                                `${context.dataset.label}: ${format(context.raw)}`,
                        },
                    },
                },
                scales: {
                    x: { stacked: true },
                    y: { stacked: true },
                },
            },
        };
    }

    get hasMoreChartRows() {
        return (this.state.data?.rows.length || 0) > 8;
    }

    getStatusClass(status) {
        return {
            new: "text-bg-primary",
            lost: "text-bg-secondary",
            continuing: "text-bg-light",
            mixed: "text-bg-info",
            zero_quantity: "text-bg-light",
        }[status] || "text-bg-light";
    }

    statusLabel(status) {
        return status === "zero_quantity" ? _t("zero quantity") : status;
    }

    async openRecords(row, periodIndex) {
        this.state.error = null;
        try {
            const period = this.selectedPeriods[periodIndex];
            const action = await this.orm.call(
                "mis.report.instance",
                "action_open_change_analysis_records",
                [
                    [this.props.resId],
                    this.state.kpiName,
                    this.state.dimension,
                    row[`${this.state.dimension}_id`] || false,
                    period.id,
                ]
            );
            this.props.close();
            await this.action.doAction(action);
        } catch (error) {
            this.state.error = this.getErrorMessage(error);
        }
    }
}

function openChangeAnalysisDialog(env, action) {
    env.services.dialog.add(ChangeAnalysisDialog, {
        resId: action.params.res_id,
    });
}

registry
    .category("actions")
    .add("mis_builder_change_analysis.change_analysis_dialog", openChangeAnalysisDialog);
