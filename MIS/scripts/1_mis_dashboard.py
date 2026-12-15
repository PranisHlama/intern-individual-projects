# Seed the Odoo 20 MIS dashboard and Aug/Sep data. Safe to rerun by record names.
company = env.company
Report = env['mis.report'].sudo()
report = Report.search([('name', '=', 'Monthly Purchase Spend')], limit=1)
if not report:
    po_model = env['ir.model'].sudo().search([('model', '=', 'purchase.order')], limit=1)
    quant_model = env['ir.model'].sudo().search([('model', '=', 'stock.quant')], limit=1)
    aml_model = env['ir.model'].sudo().search([('model', '=', 'account.move.line')], limit=1)
    def field(model, name):
        return env['ir.model.fields'].sudo().search([('model', '=', model), ('name', '=', name)], limit=1)
    report = Report.create({'name': 'Monthly Purchase Spend', 'move_lines_source': aml_model.id})
    env['mis.report.query'].sudo().create([
        {'name': 'purchases', 'model_id': po_model.id, 'field_ids': [(6, 0, [field('purchase.order', 'amount_total').id])], 'aggregate': 'sum', 'date_field': field('purchase.order', 'date_order').id, 'report_id': report.id},
        {'name': 'stock_val', 'model_id': quant_model.id, 'field_ids': [(6, 0, [field('stock.quant', 'value').id])], 'aggregate': 'sum', 'date_field': field('stock.quant', 'write_date').id, 'domain': "[('location_id.usage','=','internal')]", 'report_id': report.id},
    ])
    env['mis.report.kpi'].sudo().create([
        {'name': 'monthly_purchase_spend', 'description': 'Monthly Purchase Spend KPI', 'expression': 'purchases.amount_total', 'report_id': report.id},
        {'name': 'stock_value_on_hand', 'description': 'Stock Value on Hand', 'expression': 'stock_val.value', 'report_id': report.id},
        {'name': 'po_count', 'description': 'PO Count', 'expression': 'purchases.count', 'report_id': report.id},
        {'name': 'average_order_value', 'description': 'Average Order Value', 'expression': 'purchases.amount_total / purchases.count', 'report_id': report.id},
    ])
instance_model = env['mis.report.instance'].sudo()
instance = instance_model.search([('name', '=', 'Himalayan Coffee - Monthly Dashboard')], limit=1)
if not instance:
    instance = instance_model.create({
        'name': 'Himalayan Coffee - Monthly Dashboard', 'report_id': report.id,
        'comparison_mode': True, 'date': '2026-09-15', 'company_id': company.id,
        'period_ids': [(0, 0, {'name': 'Previous Month', 'mode': 'relative', 'type': 'm', 'source': 'actuals', 'offset': -1, 'duration': 1, 'sequence': 101}),
                       (0, 0, {'name': 'This Month', 'mode': 'relative', 'type': 'm', 'source': 'actuals', 'offset': 0, 'duration': 1, 'sequence': 102})]
    })
Partner = env['res.partner'].sudo()
Product = env['product.template'].sudo()
PO = env['purchase.order'].sudo()
for supplier_name in ['Himalayan Coffee Seed Supplier', 'Kathmandu Packaging Seed Supplier']:
    if not Partner.search([('name', '=', supplier_name)], limit=1):
        Partner.create({'name': supplier_name, 'supplier_rank': 1, 'company_id': False})
for product_name, cost in [('Himalayan Arabica Beans Seed', 1200.0), ('Coffee Packaging Seed', 250.0)]:
    if not Product.search([('name', '=', product_name)], limit=1):
        Product.create({'name': product_name, 'type': 'consu', 'is_storable': True, 'purchase_ok': True, 'standard_price': cost, 'list_price': cost})
po_specs = [
    ('PO-SEED-2026-08', 'Himalayan Coffee Seed Supplier', 'Himalayan Arabica Beans Seed', 2026, 8, 12, 10),
    ('PO-SEED-2026-09', 'Kathmandu Packaging Seed Supplier', 'Coffee Packaging Seed', 2026, 9, 14, 25),
]
for po_name, supplier_name, product_name, year, month, day, qty in po_specs:
    if not PO.search([('name', '=', po_name)], limit=1):
        partner = Partner.search([('name', '=', supplier_name)], limit=1)
        product = Product.search([('name', '=', product_name)], limit=1).product_variant_id
        po = PO.create({'name': po_name, 'partner_id': partner.id, 'date_order': '%04d-%02d-%02d 10:00:00' % (year, month, day), 'currency_id': company.currency_id.id, 'company_id': company.id, 'order_line': [(0, 0, {'name': product.display_name, 'product_id': product.id, 'product_qty': qty, 'price_unit': product.standard_price, 'date_planned': '%04d-%02d-%02d 10:00:00' % (year, month, day)})]})
        po.button_confirm()
Quant = env['stock.quant'].sudo().with_context(inventory_mode=True)
location = env['stock.location'].sudo().search([('usage', '=', 'internal'), ('company_id', '=', company.id)], limit=1)
if not location:
    location = env['stock.location'].sudo().search([('usage', '=', 'internal')], limit=1)
for product_name, qty, date_text in [('Himalayan Arabica Beans Seed', 35.0, '2026-08-20 10:00:00'), ('Coffee Packaging Seed', 80.0, '2026-09-20 10:00:00')]:
    product = Product.search([('name', '=', product_name)], limit=1).product_variant_id
    if not Quant.search_count([('product_id', '=', product.id), ('location_id', '=', location.id), ('company_id', '=', company.id)]):
        Quant._update_available_quantity(product, location, quantity=qty)
env.flush_all()
for product_name, date_text in [('Himalayan Arabica Beans Seed', '2026-08-20 10:00:00'), ('Coffee Packaging Seed', '2026-09-20 10:00:00')]:
    product = Product.search([('name', '=', product_name)], limit=1).product_variant_id
    env.cr.execute("UPDATE stock_quant SET write_date = %s::timestamp WHERE product_id = %s AND location_id = %s AND company_id = %s", [date_text, product.id, location.id, company.id])
env.cr.commit()
print('SEEDED report=%s queries=%s kpis=%s instance=%s periods=%s purchase_orders=%s quants=%s' % (report.id, len(report.query_ids), len(report.kpi_ids), instance.id, len(instance.period_ids), PO.search_count([('name', 'in', ['PO-SEED-2026-08', 'PO-SEED-2026-09'])]), Quant.search_count([('product_id.name', 'in', ['Himalayan Arabica Beans Seed', 'Coffee Packaging Seed']), ('location_id.usage', '=', 'internal')])))