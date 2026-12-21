from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged

from ..models.expression_dependencies import resolve_kpi_attribution


@tagged("post_install", "-at_install")
class TestExpressionMapping(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.report = cls.env["mis.report"].create(
            {"name": "Monthly Purchase Spend"}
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
        cls.purchase_query = cls.env["mis.report.query"].create(
            {
                "name": "purchases",
                "model_id": cls.purchase_model.id,
                "field_ids": [Command.set([cls.purchase_fields["amount_total"].id])],
                "aggregate": "sum",
                "date_field": cls.purchase_fields["date_order"].id,
                "domain": "[('state', 'in', ('purchase', 'done'))]",
                "report_id": cls.report.id,
            }
        )
        cls.stock_query = cls.env["mis.report.query"].create(
            {
                "name": "stock_val",
                "model_id": cls.stock_model.id,
                "field_ids": [Command.set([cls.stock_fields["value"].id])],
                "aggregate": "sum",
                "date_field": cls.stock_fields["write_date"].id,
                "domain": "[('location_id.usage', '=', 'internal')]",
                "report_id": cls.report.id,
            }
        )
        for name, expression in (
            ("monthly_purchase_spend", "purchases.amount_total"),
            ("po_count", "purchases.count"),
            (
                "average_order_value",
                "monthly_purchase_spend / po_count",
            ),
            ("stock_value_on_hand", "stock_val.value"),
        ):
            cls._create_kpi(name, expression)

    @classmethod
    def _create_kpi(cls, name, expression, multi=False):
        return cls.env["mis.report.kpi"].create(
            {
                "name": name,
                "description": name.replace("_", " ").title(),
                "expression": expression,
                "multi": multi,
                "report_id": cls.report.id,
            }
        )

    def test_monthly_purchase_spend_template_mappings(self):
        expected = {
            "monthly_purchase_spend": (
                "amount",
                "purchases",
                "amount_total",
                "purchase.order",
                [("purchases", "amount_total")],
                "sum",
            ),
            "po_count": (
                "count",
                "purchases",
                None,
                "purchase.order",
                [("purchases", "count")],
                "sum",
            ),
            "average_order_value": (
                "ratio",
                "purchases",
                None,
                "purchase.order",
                [
                    ("purchases", "amount_total"),
                    ("purchases", "count"),
                ],
                "sum",
            ),
            "stock_value_on_hand": (
                "unsupported",
                "stock_val",
                "value",
                "stock.quant",
                [("stock_val", "value")],
                "sum",
            ),
        }
        for name, values in expected.items():
            with self.subTest(kpi=name):
                result = resolve_kpi_attribution(self.report, name)
                self.assertEqual(
                    (
                        result["kind"],
                        result["query"],
                        result["field"],
                        result["source_model"],
                        result["dependencies"],
                        result["aggregate"],
                    ),
                    values,
                )
        self.assertEqual(
            resolve_kpi_attribution(self.report, "stock_value_on_hand")["reason"],
            "current-state value, not a historical snapshot",
        )

    def test_non_additive_aggregate_rejects_amount_but_allows_count(self):
        average_query = self.env["mis.report.query"].create(
            {
                "name": "average_purchases",
                "model_id": self.purchase_model.id,
                "field_ids": [
                    Command.set([self.purchase_fields["amount_total"].id])
                ],
                "aggregate": "avg",
                "date_field": self.purchase_fields["date_order"].id,
                "report_id": self.report.id,
            }
        )
        self.assertTrue(average_query)
        amount = self._create_kpi(
            "average_purchase_amount", "average_purchases.amount_total"
        )
        count = self._create_kpi(
            "average_purchase_count", "average_purchases.count"
        )

        amount_result = resolve_kpi_attribution(self.report, amount.name)
        self.assertEqual(amount_result["kind"], "unsupported")
        self.assertEqual(
            amount_result["reason"],
            "non-additive aggregate: contributions only work for sum",
        )
        self.assertEqual(amount_result["aggregate"], "avg")
        self.assertEqual(
            amount_result["dependencies"],
            [("average_purchases", "amount_total")],
        )

        count_result = resolve_kpi_attribution(self.report, count.name)
        self.assertEqual(count_result["kind"], "count")
        self.assertEqual(count_result["query"], "average_purchases")
        self.assertEqual(count_result["field"], None)
        self.assertEqual(count_result["aggregate"], "avg")
        self.assertEqual(
            count_result["dependencies"], [("average_purchases", "count")]
        )

    def test_expression_whitespace_and_newline_are_accepted(self):
        kpi = self._create_kpi(
            "whitespace_expression", "  purchases.amount_total\n"
        )
        result = resolve_kpi_attribution(self.report, kpi.name)
        self.assertEqual(result["kind"], "amount")
        self.assertEqual(result["query"], "purchases")
        self.assertEqual(result["field"], "amount_total")

    def test_expression_empty_after_strip_is_unsupported(self):
        kpi = self._create_kpi("empty_expression", " \n ")
        result = resolve_kpi_attribution(self.report, kpi.name)
        self.assertEqual(result["kind"], "unsupported")
        self.assertEqual(result["reason"], "KPI has an empty expression.")

    def test_internal_reporting_user_can_resolve_configuration(self):
        account_manager = self.env.ref("account.group_account_manager")
        internal_user = self.env.ref("base.group_user")
        system = self.env.ref("base.group_system")
        user = self.env["res.users"].create(
            {
                "name": "MIS Resolver Test User",
                "login": "mis-resolver-test-user",
                "group_ids": [
                    Command.set([internal_user.id, account_manager.id])
                ],
            }
        )
        user_groups = user.sudo().all_group_ids
        self.assertIn(account_manager, user_groups)
        self.assertNotIn(system, user_groups)
        try:
            result = resolve_kpi_attribution(
                self.report.with_user(user), "monthly_purchase_spend"
            )
        except AccessError as error:
            self.fail("Resolver raised AccessError for reporting user: %s" % error)
        self.assertEqual(result["kind"], "amount")
        self.assertEqual(result["query"], "purchases")
        self.assertEqual(result["field"], "amount_total")

    def test_derived_kpi_chain_including_subkpi_expression(self):
        subkpi = self.env["mis.report.subkpi"].create(
            {
                "name": "actual",
                "description": "Actual",
                "report_id": self.report.id,
            }
        )
        base = self._create_kpi("subkpi_base", None, multi=True)
        self.env["mis.report.kpi.expression"].create(
            {
                "kpi_id": base.id,
                "subkpi_id": subkpi.id,
                "name": "purchases.amount_total",
            }
        )
        derived = self._create_kpi("derived_spend", "subkpi_base")
        derived_chain = self._create_kpi(
            "derived_spend_chain", derived.name
        )
        self.assertEqual(
            resolve_kpi_attribution(self.report, derived_chain.name),
            {
                "kind": "amount",
                "query": "purchases",
                "field": "amount_total",
                "source_model": "purchase.order",
                "dependencies": [("purchases", "amount_total")],
                "reason": "Query field attribution.",
                "aggregate": "sum",
            },
        )

    def test_kpi_cycle_is_unsupported(self):
        self._create_kpi("cycle_a", "cycle_b")
        self._create_kpi("cycle_b", "cycle_a")
        result = resolve_kpi_attribution(self.report, "cycle_a")
        self.assertEqual(result["kind"], "unsupported")
        self.assertIn("cycle", result["reason"])

    def test_different_queries_are_unsupported(self):
        other_query = self.env["mis.report.query"].create(
            {
                "name": "other_purchases",
                "model_id": self.purchase_model.id,
                "field_ids": [
                    Command.set([self.purchase_fields["amount_total"].id])
                ],
                "aggregate": "sum",
                "date_field": self.purchase_fields["date_order"].id,
                "report_id": self.report.id,
            }
        )
        self.assertTrue(other_query)
        self._create_kpi(
            "combined_spend",
            "purchases.amount_total + other_purchases.amount_total",
        )
        result = resolve_kpi_attribution(self.report, "combined_spend")
        self.assertEqual(result["kind"], "unsupported")
        self.assertEqual(
            result["dependencies"],
            [
                ("purchases", "amount_total"),
                ("other_purchases", "amount_total"),
            ],
        )
        self.assertIn("different queries", result["reason"])

    def test_accounting_variable_is_unsupported(self):
        self._create_kpi("accounting_balance", "balp[70%]")
        result = resolve_kpi_attribution(self.report, "accounting_balance")
        self.assertEqual(result["kind"], "unsupported")
        self.assertIn("Accounting-variable", result["reason"])

    def test_unknown_name_is_unsupported(self):
        self._create_kpi("unknown_reference", "not_a_kpi")
        result = resolve_kpi_attribution(self.report, "unknown_reference")
        self.assertEqual(result["kind"], "unsupported")
        self.assertIn("Unknown expression name", result["reason"])
