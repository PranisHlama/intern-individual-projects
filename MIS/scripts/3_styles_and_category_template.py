# Seed MIS report styles, a second report template ("Purchase Breakdown by
# Category"), a report instance using it, and one example quick report.
# Run with:  odoo shell -c /etc/odoo/odoo.conf -d <your database> < this file
# Safe to rerun: records are found by name. The existing "Monthly Purchase
# Spend" template and its four reports are not changed.

from odoo import Command

PREFIX = "Himalayan - "

# ---------------------------------------------------------------------------
# 1. Styles. Each attribute has an "inherit" flag; False means "use my value".
#    A row's final style = report style, then the KPI style on top of it.
# ---------------------------------------------------------------------------
STYLES = {
    "Currency (Rs.)": {"prefix_inherit": False, "prefix": "Rs.", "dp_inherit": False, "dp": 0},
    "Total (bold)": {"font_weight_inherit": False, "font_weight": "bold"},
    "Sub-item (indented)": {
        "indent_level_inherit": False,
        "indent_level": 1,
        "font_style_inherit": False,
        "font_style": "italic",
    },
    "Percentage": {"dp_inherit": False, "dp": 1},
    "Quantity (units)": {
        "prefix_inherit": False,
        "prefix": "",
        "suffix_inherit": False,
        "suffix": "units",
        "dp_inherit": False,
        "dp": 0,
    },
    "Alert (red)": {
        "color_inherit": False,
        "color": "#d9534f",
        "font_weight_inherit": False,
        "font_weight": "bold",
    },
}
Style = env["mis.report.style"]
styles = {}
for short_name, values in STYLES.items():
    name = PREFIX + short_name
    style = Style.search([("name", "=", name)], limit=1)
    if not style:
        style = Style.create({"name": name, **values})
    styles[short_name] = style

# ---------------------------------------------------------------------------
# 2. Product categories for the two Aug-Nov products, so spend can be split
#    by category (the Jun/Jul demo products already have categories).
# ---------------------------------------------------------------------------
Category = env["product.category"]
for product_name, category_name in (
    ("Himalayan Arabica Beans Seed", "Coffee Beans"),
    ("Coffee Packaging Seed", "Packaging"),
):
    category = Category.search([("name", "=", category_name)], limit=1)
    template = env["product.template"].search([("name", "=", product_name)], limit=1)
    if category and template and template.categ_id != category:
        template.categ_id = category

# ---------------------------------------------------------------------------
# 3. Template "Purchase Breakdown by Category", built on Odoo's own
#    Purchase Analysis model (purchase.report), one row per order line.
# ---------------------------------------------------------------------------
Report = env["mis.report"]
report = Report.search([("name", "=", "Purchase Breakdown by Category")], limit=1)
if not report:
    analysis = env["ir.model"]._get("purchase.report")

    def field_ids(*names):
        return env["ir.model.fields"].search(
            [("model_id", "=", analysis.id), ("name", "in", list(names))]
        ).ids

    date_field = field_ids("date_order")[0]
    confirmed = "('state', 'in', ('purchase', 'done'))"

    def query(name, extra=""):
        return Command.create(
            {
                "name": name,
                "model_id": analysis.id,
                "field_ids": [Command.set(field_ids("price_total", "untaxed_total", "qty_ordered"))],
                "aggregate": "sum",
                "date_field": date_field,
                "domain": f"[{confirmed}{extra}]",
            }
        )

    report = Report.create(
        {
            "name": "Purchase Breakdown by Category",
            "description": "Total purchase spend split into tax, coffee beans and packaging.",
            "style_id": styles["Currency (Rs.)"].id,
            "query_ids": [
                query("lines"),
                query("beans", ", ('category_id.name', '=', 'Coffee Beans')"),
                query("pack", ", ('category_id.name', '=', 'Packaging')"),
            ],
            "kpi_ids": [
                Command.create({"sequence": 10, "name": "total_spend", "description": "Total Spend (incl. tax)",
                                "expression": "lines.price_total", "style_id": styles["Total (bold)"].id}),
                Command.create({"sequence": 20, "name": "untaxed_spend", "description": "Spend before Tax",
                                "expression": "lines.untaxed_total", "style_id": styles["Sub-item (indented)"].id}),
                Command.create({"sequence": 30, "name": "tax_paid", "description": "Tax Paid",
                                "expression": "total_spend - untaxed_spend", "style_id": styles["Sub-item (indented)"].id}),
                Command.create({"sequence": 40, "name": "beans_spend", "description": "Coffee Beans Spend",
                                "expression": "beans.price_total", "style_id": styles["Sub-item (indented)"].id}),
                Command.create({"sequence": 50, "name": "pack_spend", "description": "Packaging Spend",
                                "expression": "pack.price_total", "style_id": styles["Sub-item (indented)"].id}),
                Command.create({
                    "sequence": 60,
                    "name": "pack_share",
                    "description": "Packaging Share of Spend",
                    "expression": "pack_spend / total_spend",
                    "type": "pct",
                    "compare_method": "diff",
                    "style_id": styles["Percentage"].id,
                    # MIS Builder's own conditional style: red above 90 %.
                    "style_expression": "pack_share and pack_share > 0.9 and '%sAlert (red)' or None" % PREFIX,
                }),
                Command.create({"sequence": 70, "name": "units_ordered", "description": "Units Ordered",
                                "expression": "lines.qty_ordered", "style_id": styles["Quantity (units)"].id}),
            ],
        }
    )

# ---------------------------------------------------------------------------
# 4. A report instance: October vs November 2026, like the other reports.
# ---------------------------------------------------------------------------
Instance = env["mis.report.instance"]
instance_name = "Himalayan Coffee - Category Breakdown"
instance = Instance.search([("name", "=", instance_name)], limit=1)
if not instance:
    instance = Instance.create(
        {
            "name": instance_name,
            "report_id": report.id,
            "date": "2026-11-15",
            "company_id": env.company.id,
            "period_ids": [
                Command.create({"name": "Previous Month", "mode": "relative", "type": "m", "source": "actuals",
                                "offset": -1, "duration": 1, "sequence": 101}),
                Command.create({"name": "This Month", "mode": "relative", "type": "m", "source": "actuals",
                                "offset": 0, "duration": 1, "sequence": 102}),
            ],
        }
    )

# ---------------------------------------------------------------------------
# 5. One example quick report, as created by "Run Quick Report".
#    Quick reports are temporary: MIS Builder deletes them 24 hours after
#    their last change. Create a new one live with the button any time.
# ---------------------------------------------------------------------------
quick_name = "Purchase Breakdown by Category"
if not Instance.search_count([("temporary", "=", True), ("report_id", "=", report.id)]):
    Instance.create(
        {
            "name": quick_name,
            "report_id": report.id,
            "temporary": True,
            "comparison_mode": False,
            "date_from": "2026-09-01",
            "date_to": "2026-11-30",
            "company_id": env.company.id,
        }
    )

env.cr.commit()
print(
    "SEEDED styles=%s template=%s instance=%s quick_reports=%s"
    % (
        len(styles),
        report.id,
        instance.id,
        Instance.search_count([("temporary", "=", True)]),
    )
)
