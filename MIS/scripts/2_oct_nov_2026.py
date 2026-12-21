# Seed October and November 2026 purchase data and two new MIS report instances.
# Run with:  odoo shell -c /etc/odoo/odoo.conf -d <your database> < seed_oct_nov_2026.py
# Safe to rerun: orders are found by their vendor reference (SEED-OCTNOV-...),
# instances and watches by name.
#
# Story
#   October  (vs September): Kathmandu Packaging raises its price ~10 % while
#            fewer packaging units are bought; the beans supplier returns.
#            -> total spend roughly flat, price effect up, volume effect down.
#   November (vs October):   Kathmandu Packaging is replaced by a new, cheaper
#            supplier (Everest Packaging); more beans for the season.
#            -> new and lost suppliers, packaging price down, beans volume up.
#
# The large-purchase-order automation rule is paused while these back-dated
# orders are loaded (they are historical data, not new purchases) and
# re-activated at the end of the script.

from odoo import Command

PREFIX = "SEED-OCTNOV-"
company = env.company
Partner = env["res.partner"]
Product = env["product.product"]
PO = env["purchase.order"]

packaging = Product.search([("name", "=", "Coffee Packaging Seed")], limit=1)
beans = Product.search([("name", "=", "Himalayan Arabica Beans Seed")], limit=1)
assert packaging and beans, "Seed products from seed_mis_dashboard.py are missing"

kathmandu = Partner.search([("name", "=", "Kathmandu Packaging Seed Supplier")], limit=1)
himalayan = Partner.search([("name", "=", "Himalayan Coffee Seed Supplier")], limit=1)
assert kathmandu and himalayan, "Seed vendors from seed_mis_dashboard.py are missing"
everest = Partner.search([("name", "=", "Everest Packaging Supplier")], limit=1)
if not everest:
    everest = Partner.create({"name": "Everest Packaging Supplier", "supplier_rank": 1})

# (reference, vendor, date, product, quantity, unit price before 15 % tax)
ORDERS = [
    # October 2026: packaging 18 units at 19,500 (September: 21 at ~17,756)
    ("2026-10-01", kathmandu, "2026-10-05 10:00:00", packaging, 6, 19500.0),
    ("2026-10-02", kathmandu, "2026-10-14 10:00:00", packaging, 6, 19500.0),
    ("2026-10-03", kathmandu, "2026-10-24 10:00:00", packaging, 6, 19500.0),
    ("2026-10-04", himalayan, "2026-10-09 10:00:00", beans, 4, 3600.0),
    ("2026-10-05", himalayan, "2026-10-21 10:00:00", beans, 4, 3600.0),
    # November 2026: new packaging supplier, 22 units at 17,000; 14 units of beans
    ("2026-11-01", everest, "2026-11-04 10:00:00", packaging, 8, 17000.0),
    ("2026-11-02", everest, "2026-11-13 10:00:00", packaging, 7, 17000.0),
    ("2026-11-03", everest, "2026-11-23 10:00:00", packaging, 7, 17000.0),
    ("2026-11-04", himalayan, "2026-11-06 10:00:00", beans, 5, 3600.0),
    ("2026-11-05", himalayan, "2026-11-16 10:00:00", beans, 5, 3600.0),
    ("2026-11-06", himalayan, "2026-11-26 10:00:00", beans, 4, 3600.0),
]

automations = env["base.automation"].search([("active", "=", True), ("model_id.model", "=", "purchase.order")])
automations.active = False
created = 0
try:
    for ref, vendor, date_order, product, qty, price in ORDERS:
        if PO.search_count([("partner_ref", "=", PREFIX + ref)]):
            continue
        order = PO.create(
            {
                "partner_id": vendor.id,
                "partner_ref": PREFIX + ref,
                "company_id": company.id,
                "currency_id": company.currency_id.id,
                "date_order": date_order,
                "order_line": [
                    Command.create(
                        {
                            "name": product.display_name,
                            "product_id": product.id,
                            "product_qty": qty,
                            "price_unit": price,
                            "date_planned": date_order,
                            "tax_ids": [Command.set(product.supplier_taxes_id.ids)],
                        }
                    )
                ],
            }
        )
        order.button_confirm()
        order.date_order = date_order  # keep the historical date after confirmation
        created += 1
finally:
    automations.active = True

# Two report instances, copied from the Monthly Dashboard (same template and
# relative periods "Previous Month" / "This Month"), with a different pivot date.
Instance = env["mis.report.instance"]
dashboard = Instance.search([("name", "=", "Himalayan Coffee - Monthly Dashboard")], limit=1)
new_instances = {}
for name, pivot in (
    ("Himalayan Coffee - October Review", "2026-10-15"),
    ("Himalayan Coffee - November Review", "2026-11-15"),
):
    instance = Instance.search([("name", "=", name)], limit=1)
    if not instance:
        # MIS Builder's copy() always names the result "<name> (copy)", so the
        # name is set after copying.
        instance = dashboard.copy({"date": pivot})
        instance.name = name
    # Periods are copied as "<name> (copy)" as well; restore the original names.
    for period in instance.period_ids:
        period.name = period.name.removesuffix(" (copy)")
    new_instances[name] = instance

# KPI Watch targets on the new reports
admin = env.ref("base.user_admin")
Watch = env["mis.report.kpi.watch"]
WATCHES = [
    ("Himalayan Coffee - October Review", "monthly_purchase_spend", 420000.0),
    ("Himalayan Coffee - October Review", "po_count", 10.0),
    ("Himalayan Coffee - November Review", "monthly_purchase_spend", 420000.0),
    ("Himalayan Coffee - November Review", "po_count", 10.0),
]
for instance_name, kpi_name, target in WATCHES:
    instance = new_instances[instance_name]
    kpi = instance.report_id.kpi_ids.filtered(lambda k: k.name == kpi_name)
    if not Watch.search_count([("instance_id", "=", instance.id), ("kpi_id", "=", kpi.id)]):
        Watch.create(
            {
                "instance_id": instance.id,
                "kpi_id": kpi.id,
                "target": target,
                "direction": "lower",
                "tolerance_pct": 10.0,
                "user_id": admin.id,
            }
        )

env.cr.commit()
print(
    "SEEDED orders_created=%s automations_paused_and_restored=%s instances=%s"
    % (created, len(automations), [i.id for i in new_instances.values()])
)
