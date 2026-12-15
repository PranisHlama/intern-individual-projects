/** @odoo-module **/

import { Dialog } from "@web/core/dialog/dialog";
import { useChart } from "@web/core/utils/chart_hook";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";

/** Dialog showing values already computed by MIS Builder's KpiMatrix. */
export class VarianceChartDialog extends Component {
    static template = "mis_builder_variance.VarianceChartDialog";
    static components = { Dialog };
    props = useProps({ resId: t.number(), close: t.function().optional() });

    setup() {
        this.orm = useService("orm");
        this.state = proxy({ loading: true, data: null, selectedKpi: 0 });
        this.barChart = useChart(() => this.getBarConfig());
        this.pieChart = useChart(() => this.getPieConfig());

        onWillStart(async () => {
            this.state.data = await this.orm.call(
                "mis.report.instance",
                "get_variance_chart_data",
                [[this.props.resId]]
            );
            this.state.loading = false;
        });
    }

    get periods() {
        return this.state.data?.periods || [];
    }

    get selectedKpi() {
        return this.state.data?.kpis[this.state.selectedKpi];
    }

    get pieStatus() {
        const kpi = this.selectedKpi;
        if (!kpi) {
            return { type: "empty", message: "No KPI data is available." };
        }
        if (kpi.previous === null || kpi.current === null) {
            const available = kpi.previous === null ? this.periods[1]?.name : this.periods[0]?.name;
            return { type: "partial", message: `Only ${available} has data for this KPI.` };
        }
        if (kpi.previous + kpi.current <= 0) {
            return { type: "empty", message: "This KPI has no positive combined value to show as a pie." };
        }
        return { type: "ready" };
    }

    onKpiChange(ev) {
        this.state.selectedKpi = Number(ev.target.value);
    }

    getBarConfig() {
        const [previous, current] = this.periods;
        const kpis = this.state.data?.kpis || [];
        return {
            type: "bar",
            data: {
                labels: kpis.map((kpi) => kpi.name),
                datasets: [
                    {
                        label: previous?.name,
                        data: kpis.map((kpi) => kpi.previous),
                        backgroundColor: "#714B67",
                    },
                    {
                        label: current?.name,
                        data: kpis.map((kpi) => kpi.current),
                        backgroundColor: "#00A09D",
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                // Chart.js leaves null points unplotted: missing values are never shown as zero bars.
                spanGaps: false,
                plugins: { legend: { position: "top" } },
                scales: { y: { beginAtZero: true } },
            },
        };
    }

    getPieConfig() {
        const [previous, current] = this.periods;
        return {
            type: "pie",
            data: {
                labels: [previous?.name, current?.name],
                datasets: [
                    {
                        data: [this.selectedKpi?.previous, this.selectedKpi?.current],
                        backgroundColor: ["#714B67", "#00A09D"],
                    },
                ],
            },
            options: { responsive: true, maintainAspectRatio: false },
        };
    }
}

/** A client action keeps the user on the report instance and opens a native dialog. */
function openVarianceChart(env, action) {
    env.services.dialog.add(VarianceChartDialog, { resId: action.params.res_id });
}

registry.category("actions").add("mis_builder_variance.variance_chart", openVarianceChart);
