import json

company = env.company
if company.currency_id.name != "USD":
    raise ValueError(
        "The active company currency is %s, expected USD."
        % company.currency_id.name
    )

Category = env["product.category"].sudo()
Partner = env["res.partner"].sudo()
Product = env["product.template"].sudo()
PurchaseOrder = env["purchase.order"].sudo()
Activity = env["mail.activity"].sudo()

categories = {}
for name in ("Coffee Beans", "Packaging", "Equipment"):
    categories[name] = Category.search([("name", "=", name)], limit=1) or Category.create(
        {"name": name}
    )

vendors = {}
vendor_vat_markers = {
    "Himalayan Beans Supplier": "TEST-NO-REAL-VAT-HIMALAYAN",
    "Terai Packaging Supplier": "TEST-NO-REAL-VAT-TERAI",
}
for name in ("Himalayan Beans Supplier", "Terai Packaging Supplier"):
    vendor = Partner.search([("name", "=", name)], limit=1)
    if not vendor:
        vendor_values = {"name": name, "vat": vendor_vat_markers[name]}
        if "supplier_rank" in Partner._fields:
            vendor_values["supplier_rank"] = 1
        vendor = Partner.create(vendor_values)
    elif not vendor.is_company or (
        "supplier_rank" in Partner._fields and vendor.supplier_rank < 1
    ):
        raise ValueError("Existing vendor %r is not configured as a supplier." % name)
    vendors[name] = vendor

kg = env.ref("uom.product_uom_kgm", raise_if_not_found=False)
product_specs = (
    ("Arabica Beans (kg)", "Coffee Beans", 5.0, kg),
    ("Paper Cups (box)", "Packaging", 1.0, False),
    ("Espresso Cleaner (bottle)", "Packaging", 2.0, False),
    ("Milk Frother", "Equipment", 25.0, False),
)
products = {}
for name, category_name, cost, uom in product_specs:
    product = Product.search([("name", "=", name)], limit=1)
    if not product:
        values = {
            "name": name,
            "categ_id": categories[category_name].id,
            "type": "consu",
            "is_storable": True,
            "purchase_ok": True,
            "standard_price": cost,
            "list_price": cost,
        }
        if uom:
            values["uom_id"] = uom.id
        product = Product.create(values)
    elif (
        product.categ_id != categories[category_name]
        or not product.purchase_ok
        or product.standard_price <= 0
    ):
        raise ValueError(
            "Existing product %r does not match the requested category, "
            "purchase setting, and non-zero cost." % name
        )
    products[name] = product

order_specs = (
    (
        "EXPLAIN-DEMO-2026-06-HIMALAYAN",
        "Himalayan Beans Supplier",
        "2026-06-15 10:00:00",
        (
            ("Arabica Beans (kg)", 100, 12.00),
            ("Paper Cups (box)", 40, 8.00),
        ),
    ),
    (
        "EXPLAIN-DEMO-2026-06-TERAI",
        "Terai Packaging Supplier",
        "2026-06-15 10:00:00",
        (
            ("Paper Cups (box)", 60, 7.50),
            ("Espresso Cleaner (bottle)", 20, 15.00),
        ),
    ),
    (
        "EXPLAIN-DEMO-2026-07-HIMALAYAN",
        "Himalayan Beans Supplier",
        "2026-07-15 10:00:00",
        (
            ("Arabica Beans (kg)", 130, 13.50),
            ("Paper Cups (box)", 40, 8.00),
        ),
    ),
    (
        "EXPLAIN-DEMO-2026-07-TERAI",
        "Terai Packaging Supplier",
        "2026-07-15 10:00:00",
        (
            ("Paper Cups (box)", 90, 7.00),
            ("Milk Frother", 5, 60.00),
        ),
    ),
)

activity_ids_before = set(Activity.search([]).ids)
order_origins = []
for origin, vendor_name, order_date, lines in order_specs:
    order_origins.append(origin)
    existing_order = PurchaseOrder.search([("origin", "=", origin)], limit=1)
    if existing_order:
        if existing_order.state not in ("purchase", "done"):
            raise ValueError(
                "Existing demo order %r is not confirmed (state=%s)."
                % (origin, existing_order.state)
            )
        continue
    order = PurchaseOrder.create(
        {
            "partner_id": vendors[vendor_name].id,
            "company_id": company.id,
            "currency_id": company.currency_id.id,
            "date_order": order_date,
            "origin": origin,
            "order_line": [
                (
                    0,
                    0,
                    {
                        "name": products[product_name].display_name,
                        "product_id": products[product_name].product_variant_id.id,
                        "product_qty": quantity,
                        "price_unit": price,
                        "date_planned": order_date,
                    },
                )
                for product_name, quantity, price in lines
            ],
        }
    )
    if order.amount_total >= 10000:
        raise ValueError(
            "Demo order %r total %s is not below 10,000."
            % (origin, order.amount_total)
        )
    order.button_confirm()

new_activity_ids = set(Activity.search([]).ids) - activity_ids_before
if new_activity_ids:
    raise RuntimeError(
        "The demo seed created mail activities: %s" % sorted(new_activity_ids)
    )

Report = env["mis.report"].sudo()
report = Report.search([("name", "=", "Monthly Purchase Spend")], limit=1)
if not report:
    raise ValueError("The Monthly Purchase Spend report template was not found.")

Instance = env["mis.report.instance"].sudo()
instance = Instance.search(
    [("name", "=", "Himalayan Coffee - Explain Demo")], limit=1
)
if not instance:
    instance = Instance.create(
        {
            "name": "Himalayan Coffee - Explain Demo",
            "report_id": report.id,
            "comparison_mode": True,
            "date": "2026-07-15",
            "company_id": company.id,
            "period_ids": [
                (
                    0,
                    0,
                    {
                        "name": "Previous Month",
                        "mode": "relative",
                        "type": "m",
                        "source": "actuals",
                        "offset": -1,
                        "duration": 1,
                        "sequence": 101,
                    },
                ),
                (
                    0,
                    0,
                    {
                        "name": "This Month",
                        "mode": "relative",
                        "type": "m",
                        "source": "actuals",
                        "offset": 0,
                        "duration": 1,
                        "sequence": 102,
                    },
                ),
            ],
        }
    )
elif (
    instance.report_id != report
    or not instance.comparison_mode
    or str(instance.date) != "2026-07-15"
    or len(instance.period_ids) != 2
):
    raise ValueError(
        "Existing Explain Demo instance does not match the requested configuration."
    )

periods_by_name = {period.name: period for period in instance.period_ids}
expected_periods = {
    "Previous Month": ("relative", "m", "actuals", -1, 1),
    "This Month": ("relative", "m", "actuals", 0, 1),
}
for period_name, expected_values in expected_periods.items():
    period = periods_by_name.get(period_name)
    actual_values = (
        period.mode,
        period.type,
        period.source,
        period.offset,
        period.duration,
    ) if period else None
    if actual_values != expected_values:
        raise ValueError(
            "Explain Demo column %r does not match the requested configuration."
            % period_name
        )

env.flush_all()

print(
    "SEED_COMPLETE",
    json.dumps(
        {
            "categories": len(categories),
            "products": len(products),
            "vendors": len(vendors),
            "demo_orders": PurchaseOrder.search_count(
                [("origin", "in", order_origins)]
            ),
            "new_todo_activities": len(new_activity_ids),
            "report_instance": instance.name,
        },
        sort_keys=True,
    ),
)
env.cr.commit()
