from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged

from ..services.contribution import calculate_pair_contributions


@tagged("post_install", "-at_install")
class TestGetChangeAnalysisData(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.unit = cls.env.ref("uom.product_uom_unit")
        cls.dozen = cls.env.ref("uom.product_uom_dozen")
        cls.tax = cls.env["account.tax"].create(
            {
                "name": "Change Analysis Test Purchase 15%",
                "amount": 15,
                "amount_type": "percent",
                "type_tax_use": "purchase",
                "company_id": cls.company.id,
            }
        )
        cls.vendors = cls.env["res.partner"].create(
            [
                {
                    "name": "Himalayan Beans Supplier",
                    "supplier_rank": 1,
                },
                {
                    "name": "Terai Packaging Supplier",
                    "supplier_rank": 1,
                },
            ]
        )
        products = []
        for name in (
            "Arabica Beans (kg)",
            "Paper Cups (box)",
            "Espresso Cleaner (bottle)",
            "Milk Frother",
        ):
            template = cls.env["product.template"].create(
                {
                    "name": name,
                    "purchase_ok": True,
                    "uom_id": cls.unit.id,
                }
            )
            products.append(template.product_variant_id)
        (
            cls.arabica,
            cls.cups,
            cls.cleaner,
            cls.frother,
        ) = products

        cls._create_purchase_order(
            "June Himalayan",
            cls.vendors[0],
            "2026-06-15 12:00:00",
            [
                (cls.arabica, 100, 12.00),
                (cls.cups, 40, 8.00),
            ],
        )
        cls._create_purchase_order(
            "June Terai",
            cls.vendors[1],
            "2026-06-16 12:00:00",
            [
                (cls.cups, 60, 7.50),
                (cls.cleaner, 20, 15.00),
            ],
        )
        cls._create_purchase_order(
            "July Himalayan",
            cls.vendors[0],
            "2026-07-15 12:00:00",
            [
                (cls.arabica, 130, 13.50),
                (cls.cups, 40, 8.00),
            ],
        )
        cls._create_purchase_order(
            "July Terai",
            cls.vendors[1],
            "2026-07-16 12:00:00",
            [
                (cls.cups, 90, 7.00),
                (cls.frother, 5, 60.00),
            ],
        )

        cls.purchase_model = cls.env["ir.model"]._get("purchase.order")
        cls.purchase_fields = {
            name: cls.env["ir.model.fields"].search(
                [
                    ("model_id", "=", cls.purchase_model.id),
                    ("name", "=", name),
                ],
                limit=1,
            )
            for name in ("amount_total", "date_order")
        }
        cls.stock_model = cls.env["ir.model"]._get("stock.quant")
        cls.stock_fields = {
            name: cls.env["ir.model.fields"].search(
                [
                    ("model_id", "=", cls.stock_model.id),
                    ("name", "=", name),
                ],
                limit=1,
            )
            for name in ("value", "write_date")
        }
        cls.report = cls.env["mis.report"].create(
            {
                "name": "Change Analysis Service Test Report",
                "query_ids": [
                    Command.create(
                        {
                            "name": "purchases",
                            "model_id": cls.purchase_model.id,
                            "field_ids": [
                                Command.set(
                                    [cls.purchase_fields["amount_total"].id]
                                )
                            ],
                            "aggregate": "sum",
                            "date_field": cls.purchase_fields["date_order"].id,
                            "domain": "[('state', 'in', ('purchase', 'done'))]",
                        }
                    ),
                    Command.create(
                        {
                            "name": "stock_val",
                            "model_id": cls.stock_model.id,
                            "field_ids": [
                                Command.set([cls.stock_fields["value"].id])
                            ],
                            "aggregate": "sum",
                            "date_field": cls.stock_fields["write_date"].id,
                            "domain": "[('location_id.usage', '=', 'internal')]",
                        }
                    ),
                ],
                "kpi_ids": [
                    Command.create(
                        {
                            "name": "monthly_purchase_spend",
                            "description": "Monthly Purchase Spend",
                            "expression": "purchases.amount_total",
                        }
                    ),
                    Command.create(
                        {
                            "name": "po_count",
                            "description": "Purchase Order Count",
                            "expression": "purchases.count",
                        }
                    ),
                    Command.create(
                        {
                            "name": "average_order_value",
                            "description": "Average Order Value",
                            "expression": "monthly_purchase_spend / po_count",
                        }
                    ),
                    Command.create(
                        {
                            "name": "stock_value_on_hand",
                            "description": "Stock Value On Hand",
                            "expression": "stock_val.value",
                        }
                    ),
                ],
            }
        )
        cls.instance = cls.env["mis.report.instance"].create(
            {
                "name": "Change Analysis Service Test Instance",
                "report_id": cls.report.id,
            }
        )
        cls.previous_period = cls.env["mis.report.instance.period"].create(
            {
                "name": "Previous Month",
                "report_instance_id": cls.instance.id,
                "mode": "fix",
                "manual_date_from": "2026-06-01",
                "manual_date_to": "2026-06-30",
                "sequence": 10,
            }
        )
        cls.current_period = cls.env["mis.report.instance.period"].create(
            {
                "name": "This Month",
                "report_instance_id": cls.instance.id,
                "mode": "fix",
                "manual_date_from": "2026-07-01",
                "manual_date_to": "2026-07-31",
                "sequence": 20,
            }
        )

    @classmethod
    def _create_purchase_order(
        cls, name, vendor, date_order, lines, currency=None
    ):
        order = cls.env["purchase.order"].create(
            {
                "name": name,
                "partner_id": vendor.id,
                "company_id": cls.company.id,
                "date_order": date_order,
                **({"currency_id": currency.id} if currency else {}),
                "order_line": [
                    Command.create(
                        {
                            "name": product.name,
                            "product_id": product.id,
                            "product_qty": quantity,
                            "uom_id": cls.unit.id,
                            "price_unit": price,
                            "tax_ids": [Command.set([cls.tax.id])],
                        }
                    )
                    for product, quantity, price in lines
                ],
            }
        )
        order.button_confirm()
        return order

    def assertClose(self, actual, expected):
        self.assertLessEqual(abs(actual - expected), 0.005)

    def test_spend_by_vendor_matches_oracle(self):
        result = self.instance.get_change_analysis_data(
            "monthly_purchase_spend", "vendor"
        )
        rows = {row["label"]: row for row in result["rows"]}
        self.assertClose(result["total"]["value0"], 2610.5)
        self.assertClose(result["total"]["value1"], 3455.75)
        self.assertClose(result["total"]["delta"], 845.25)
        self.assertClose(rows["Himalayan Beans Supplier"]["delta"], 638.25)
        self.assertClose(rows["Himalayan Beans Supplier"]["volume"], 439.875)
        self.assertClose(rows["Himalayan Beans Supplier"]["price"], 198.375)
        self.assertClose(rows["Terai Packaging Supplier"]["delta"], 207)
        self.assertClose(rows["Terai Packaging Supplier"]["volume"], 250.125)
        self.assertClose(rows["Terai Packaging Supplier"]["price"], -43.125)
        self.assertTrue(all(item["matches"] for item in result["reconciliation"]))
        self.assertTrue(result["management_insight"]["reliable"])
        self.assertEqual(
            result["management_insight"]["key_factor"]["label"], "Volume effect"
        )
        self.assertEqual(
            result["management_insight"]["main_contributor"]["label"],
            "Himalayan Beans Supplier",
        )
        self.assertEqual(
            result["management_insight"]["main_contributor"]["direction"],
            "increased",
        )
        self.assertClose(
            result["management_insight"]["main_contributor"]["delta"],
            638.25,
        )
        self.assertAlmostEqual(
            result["management_insight"]["main_contributor"]["share"],
            638.25 / 845.25,
            delta=0.0001,
        )
        children = {
            row["label"]: {child["label"]: child for child in row["children"]}
            for row in result["rows"]
        }
        self.assertAlmostEqual(
            children["Himalayan Beans Supplier"]["Arabica Beans (kg)"]["p0"],
            13.8,
            delta=0.0005,
        )
        self.assertAlmostEqual(
            children["Himalayan Beans Supplier"]["Arabica Beans (kg)"]["p1"],
            15.525,
            delta=0.0005,
        )
        self.assertEqual(
            children["Terai Packaging Supplier"]["Espresso Cleaner (bottle)"][
                "status"
            ],
            "lost",
        )
        self.assertIsNone(
            children["Terai Packaging Supplier"]["Espresso Cleaner (bottle)"][
                "p1"
            ]
        )
        self.assertEqual(
            children["Terai Packaging Supplier"]["Milk Frother"]["status"],
            "new",
        )
        self.assertIsNone(
            children["Terai Packaging Supplier"]["Milk Frother"]["p0"]
        )
        for parent in result["rows"]:
            for field in ("delta", "volume", "price"):
                self.assertClose(
                    sum(child[field] for child in parent["children"]),
                    parent[field],
                )

    def test_change_analysis_options_only_include_supported_purchase_kpis(self):
        options = self.instance.get_change_analysis_options()
        self.assertEqual(
            options["kpis"],
            [
                {
                    "name": "monthly_purchase_spend",
                    "label": "Monthly Purchase Spend",
                    "kind": "amount",
                    "dimensions": ["vendor", "product"],
                },
                {
                    "name": "po_count",
                    "label": "Purchase Order Count",
                    "kind": "count",
                    "dimensions": ["vendor"],
                },
            ],
        )
        self.assertEqual(
            [period["name"] for period in options["periods"]],
            ["Previous Month", "This Month"],
        )
        self.assertEqual(
            options["selected_period_ids"],
            [self.previous_period.id, self.current_period.id],
        )

    def test_period_options_include_all_actual_periods_and_can_be_switched(self):
        later_period = self.env["mis.report.instance.period"].create(
            {
                "name": "Later Month",
                "report_instance_id": self.instance.id,
                "mode": "fix",
                "manual_date_from": "2026-08-01",
                "manual_date_to": "2026-08-31",
                "sequence": 30,
            }
        )

        options = self.instance.get_change_analysis_options()
        result = self.instance.get_change_analysis_data(
            "monthly_purchase_spend",
            "product",
            [self.current_period.id, later_period.id],
        )

        self.assertEqual(
            [period["name"] for period in options["periods"]],
            ["Previous Month", "This Month", "Later Month"],
        )
        self.assertEqual(
            options["selected_period_ids"],
            [self.previous_period.id, self.current_period.id],
        )
        self.assertEqual(
            [period["name"] for period in result["periods"]],
            ["This Month", "Later Month"],
        )
        self.assertIn("management_insight", result)
        self.assertEqual(
            result["management_insight"]["main_contributor"]["dimension"],
            "product",
        )
        self.assertIn(
            "previous product",
            result["management_insight"]["recommended_action"],
        )

    def test_change_analysis_options_requires_two_actual_periods(self):
        instance = self.env["mis.report.instance"].create(
            {
                "name": "Single Period Change Analysis Instance",
                "report_id": self.report.id,
            }
        )
        self.env["mis.report.instance.period"].create(
            {
                "name": "Only Period",
                "report_instance_id": instance.id,
                "mode": "fix",
                "manual_date_from": "2026-07-01",
                "manual_date_to": "2026-07-31",
            }
        )
        with self.assertRaisesRegex(UserError, "At least two actuals periods"):
            instance.get_change_analysis_options()

    def test_change_analysis_client_action_contains_instance_id(self):
        action = self.instance.action_open_change_analysis()
        self.assertEqual(action["type"], "ir.actions.client")
        self.assertEqual(
            action["tag"],
            "mis_builder_change_analysis.change_analysis_dialog",
        )
        self.assertEqual(action["params"], {"res_id": self.instance.id})

    def test_spend_by_product_matches_oracle(self):
        result = self.instance.get_change_analysis_data(
            "monthly_purchase_spend", "product"
        )
        rows = {row["label"]: row for row in result["rows"]}
        self.assertClose(rows["Arabica Beans (kg)"]["delta"], 638.25)
        self.assertLessEqual(
            abs(rows["Arabica Beans (kg)"]["share"] - 638.25 / 845.25),
            0.0001,
        )
        self.assertClose(rows["Paper Cups (box)"]["delta"], 207)
        self.assertClose(rows["Paper Cups (box)"]["volume"], 250.125)
        self.assertClose(rows["Paper Cups (box)"]["price"], -43.125)
        self.assertEqual(
            result["management_insight"]["main_contributor"]["label"],
            "Arabica Beans (kg)",
        )
        self.assertIn(
            "new product",
            result["management_insight"]["recommended_action"],
        )
        cups_children = rows["Paper Cups (box)"]["children"]
        self.assertEqual(
            [child["label"] for child in cups_children],
            ["Terai Packaging Supplier", "Himalayan Beans Supplier"],
        )
        self.assertClose(cups_children[0]["delta"], 207)
        self.assertClose(cups_children[1]["delta"], 0)
        self.assertClose(rows["Espresso Cleaner (bottle)"]["delta"], -345)
        self.assertClose(rows["Milk Frother"]["delta"], 345)

    def test_purchase_line_pair_values_match_pair_oracle(self):
        pair_values = {}
        for index, period in enumerate(
            (self.previous_period, self.current_period)
        ):
            order_domain = self.report._get_query_domain(
                self.report.query_ids.filtered(
                    lambda query: query.name == "purchases"
                ),
                period.date_from,
                period.date_to,
                period._get_additional_query_filter,
            )
            grouped = self.env["purchase.order.line"]._read_group(
                [
                    ("order_id", "any", order_domain),
                    ("display_type", "=", False),
                ],
                groupby=["partner_id", "product_id", "uom_id"],
                aggregates=["product_qty:sum", "price_total:sum"],
            )
            for vendor, product, uom, quantity, amount in grouped:
                values = pair_values.setdefault(
                    (vendor.id, product.id, uom.id),
                    {"q0": 0.0, "a0": 0.0, "q1": 0.0, "a1": 0.0},
                )
                values["q%d" % index] += quantity
                values["a%d" % index] += amount
        actual = {
            (row["vendor_id"], row["product_id"]): row
            for row in calculate_pair_contributions(pair_values)
        }
        expected = {
            (self.vendors[0].id, self.arabica.id): (638.25, 439.875, 198.375),
            (self.vendors[0].id, self.cups.id): (0, 0, 0),
            (self.vendors[1].id, self.cups.id): (207, 250.125, -43.125),
            (self.vendors[1].id, self.cleaner.id): (-345, -345, 0),
            (self.vendors[1].id, self.frother.id): (345, 345, 0),
        }
        for key, values in expected.items():
            row = actual[key]
            for field, value in zip(("delta", "volume", "price"), values):
                with self.subTest(pair=key, field=field):
                    self.assertClose(row[field], value)

    def test_amount_reconciliation_matches_fetch_queries(self):
        result = self.instance.get_change_analysis_data(
            "monthly_purchase_spend", "vendor"
        )
        self.assertEqual(
            [period["name"] for period in result["periods"]],
            ["Previous Month", "This Month"],
        )
        self.assertEqual(
            [period["date_from"] for period in result["periods"]],
            ["2026-06-01", "2026-07-01"],
        )
        self.assertTrue(all(item["matches"] for item in result["reconciliation"]))
        for item, amount in zip(
            result["reconciliation"], (2610.5, 3455.75)
        ):
            self.assertClose(item["kpi_value"], amount)
            self.assertClose(item["line_total"], amount)

    def test_admin_direct_aggregates_match_report_fetch_queries(self):
        self.assertTrue(self.env.user.has_group("base.group_system"))
        query = self.report.query_ids.filtered(
            lambda record: record.name == "purchases"
        )
        for period in (self.previous_period, self.current_period):
            with self.subTest(period=period.name):
                order_domain = self.report._get_query_domain(
                    query,
                    period.date_from,
                    period.date_to,
                    period._get_additional_query_filter,
                )
                fetched = self.report._fetch_queries(
                    period.date_from,
                    period.date_to,
                    period._get_additional_query_filter,
                )["purchases"]
                direct_amount = self.env["purchase.order"]._read_group(
                    order_domain,
                    aggregates=["amount_total:sum"],
                )[0][0]
                direct_count = self.env["purchase.order"]._read_group(
                    order_domain,
                    aggregates=["__count"],
                )[0][0]
                self.assertAlmostEqual(
                    direct_amount, fetched.amount_total, delta=0.005
                )
                self.assertEqual(direct_count, fetched.count)

    def test_count_kpi_is_grouped_by_vendor(self):
        result = self.instance.get_change_analysis_data("po_count", "vendor")
        self.assertEqual(result["total"]["value0"], 2)
        self.assertEqual(result["total"]["value1"], 2)
        self.assertTrue(all(item["matches"] for item in result["reconciliation"]))
        self.assertEqual(
            {row["label"]: (row["count0"], row["count1"]) for row in result["rows"]},
            {
                "Himalayan Beans Supplier": (1, 1),
                "Terai Packaging Supplier": (1, 1),
            },
        )
        self.assertTrue(
            all(row["status"] == "continuing" for row in result["rows"])
        )
        self.assertEqual(
            result["management_insight"]["key_factor"]["label"], "Not available"
        )

    def test_unsupported_kpis_raise_user_error(self):
        for name in ("stock_value_on_hand", "average_order_value"):
            with self.subTest(kpi=name), self.assertRaises(UserError):
                self.instance.get_change_analysis_data(name, "vendor")

    def test_count_product_dimension_and_wrong_periods_raise(self):
        with self.assertRaises(UserError):
            self.instance.get_change_analysis_data("po_count", "product")
        other_instance = self.env["mis.report.instance"].create(
            {
                "name": "Other Change Analysis Instance",
                "report_id": self.report.id,
            }
        )
        other_period = self.env["mis.report.instance.period"].create(
            {
                "name": "Other Period",
                "report_instance_id": other_instance.id,
                "mode": "fix",
                "manual_date_from": "2026-06-01",
                "manual_date_to": "2026-06-30",
            }
        )
        with self.assertRaises(UserError):
            self.instance.get_change_analysis_data(
                "monthly_purchase_spend",
                "vendor",
                [self.previous_period.id, other_period.id],
            )

        sum_period = self.env["mis.report.instance.period"].create(
            {
                "name": "Sum column",
                "report_instance_id": self.instance.id,
                "source": "sumcol",
                "mode": "none",
            }
        )
        with self.assertRaises(UserError):
            self.instance.get_change_analysis_data(
                "monthly_purchase_spend",
                "vendor",
                [self.previous_period.id, sum_period.id],
            )

    def test_different_units_for_a_pair_raise_user_error(self):
        self._create_purchase_order(
            "July Himalayan Alternate Unit",
            self.vendors[0],
            "2026-07-20 12:00:00",
            [(self.arabica, 2, 12.00)],
        ).order_line.uom_id = self.dozen
        with self.assertRaisesRegex(
            UserError, "mixed units of measure are not supported"
        ):
            self.instance.get_change_analysis_data(
                "monthly_purchase_spend", "vendor"
            )

    def test_multiple_currencies_return_warning(self):
        currency = self.env.ref("base.EUR")
        currency.active = True
        if currency == self.company.currency_id:
            currency = self.env.ref("base.USD")
            currency.active = True
        self.assertNotEqual(currency, self.company.currency_id)
        self._create_purchase_order(
            "July Euro Purchase",
            self.vendors[0],
            "2026-07-25 12:00:00",
            [(self.arabica, 1, 10.00)],
            currency=currency,
        )
        result = self.instance.get_change_analysis_data(
            "monthly_purchase_spend", "vendor"
        )
        self.assertIn(
            "mixed currencies: amounts are not converted", result["warnings"]
        )
        self.assertFalse(result["management_insight"]["reliable"])
        self.assertIsNone(result["management_insight"]["main_contributor"])

    def test_purchase_user_without_stock_access_can_analyze_spend(self):
        user = self._create_user(
            "change-analysis-purchase-user",
            [
                self.env.ref("base.group_user"),
                self.env.ref("purchase.group_purchase_user"),
            ],
        )
        self.assertNotIn(
            self.env.ref("stock.group_stock_user"), user.sudo().all_group_ids
        )
        result = self.instance.with_user(user).get_change_analysis_data(
            "monthly_purchase_spend", "vendor"
        )
        self.assertClose(result["total"]["delta"], 845.25)

    def test_user_without_purchase_access_gets_access_error(self):
        user = self._create_user(
            "change-analysis-no-purchase-user",
            [self.env.ref("base.group_user")],
        )
        with self.assertRaises(AccessError):
            self.instance.with_user(user).get_change_analysis_data(
                "monthly_purchase_spend", "vendor"
            )

    def test_action_open_change_analysis_records_returns_expected_domains(self):
        vendor_action = self.instance.action_open_change_analysis_records(
            "monthly_purchase_spend",
            "vendor",
            self.vendors[0].id,
            self.previous_period.id,
        )
        vendor_lines = self.env["purchase.order.line"].search(
            vendor_action["domain"]
        )
        self.assertEqual(vendor_action["res_model"], "purchase.order.line")
        self.assertEqual(vendor_action["view_mode"], "list,form")
        self.assertEqual(len(vendor_lines), 2)
        self.assertClose(sum(vendor_lines.mapped("price_total")), 1748.0)

        cups_action = self.instance.action_open_change_analysis_records(
            "monthly_purchase_spend",
            "product",
            self.cups.id,
            self.current_period.id,
        )
        cups_lines = self.env["purchase.order.line"].search(cups_action["domain"])
        self.assertEqual(len(cups_lines), 2)
        self.assertClose(sum(cups_lines.mapped("price_total")), 1092.5)

        frother_action = self.instance.action_open_change_analysis_records(
            "monthly_purchase_spend",
            "product",
            self.frother.id,
            self.previous_period.id,
        )
        self.assertEqual(
            self.env["purchase.order.line"].search_count(
                frother_action["domain"]
            ),
            0,
        )

        count_action = self.instance.action_open_change_analysis_records(
            "po_count",
            "vendor",
            self.vendors[1].id,
            self.current_period.id,
        )
        self.assertEqual(count_action["res_model"], "purchase.order")
        self.assertEqual(
            self.env["purchase.order"].search_count(count_action["domain"]), 1
        )

    def test_action_domain_does_not_bypass_purchase_access(self):
        action = self.instance.action_open_change_analysis_records(
            "monthly_purchase_spend",
            "vendor",
            self.vendors[0].id,
            self.previous_period.id,
        )
        user = self._create_user(
            "change-analysis-action-no-purchase",
            [self.env.ref("base.group_user")],
        )
        with self.assertRaises(AccessError):
            self.env["purchase.order.line"].with_user(user).search_count(
                action["domain"]
            )

    def test_action_invalid_period_and_unsupported_kpi_raise_user_error(self):
        with self.assertRaises(UserError):
            self.instance.action_open_change_analysis_records(
                "monthly_purchase_spend", "vendor", self.vendors[0].id, -1
            )
        with self.assertRaises(UserError):
            self.instance.action_open_change_analysis_records(
                "stock_value_on_hand",
                "vendor",
                self.vendors[0].id,
                self.previous_period.id,
            )

    def _create_user(self, login, groups):
        return self.env["res.users"].create(
            {
                "name": login,
                "login": login,
                "group_ids": [Command.set([group.id for group in groups])],
            }
        )
