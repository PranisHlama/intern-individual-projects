from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestQueryDomain(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.report = cls.env["mis.report"].create(
            {"name": "Query Domain Test"}
        )
        cls.purchase_model = cls.env["ir.model"]._get("purchase.order")
        cls.purchase_date_field = cls.env["ir.model.fields"].search(
            [
                ("model_id", "=", cls.purchase_model.id),
                ("name", "=", "date_order"),
            ],
            limit=1,
        )
        cls.purchase_query = cls.env["mis.report.query"].create(
            {
                "name": "purchases",
                "model_id": cls.purchase_model.id,
                "field_ids": [
                    Command.set([cls.purchase_date_field.id])
                ],
                "date_field": cls.purchase_date_field.id,
                "domain": "[('state', '=', 'purchase')]",
                "report_id": cls.report.id,
            }
        )
        cls.account_move_model = cls.env["ir.model"]._get("account.move")
        cls.account_move_date = cls.env["ir.model.fields"].search(
            [
                ("model_id", "=", cls.account_move_model.id),
                ("name", "=", "date"),
            ],
            limit=1,
        )
        if not cls.account_move_date:
            raise AssertionError("account.move.date field was not found.")
        cls.account_move_query = cls.env["mis.report.query"].create(
            {
                "name": "account_moves",
                "model_id": cls.account_move_model.id,
                "field_ids": [Command.set([cls.account_move_date.id])],
                "date_field": cls.account_move_date.id,
                "domain": "[('state', '=', 'posted')]",
                "report_id": cls.report.id,
            }
        )

    def test_datetime_domain_has_timezone_aware_half_open_bounds(self):
        self.assertEqual(self.purchase_date_field.ttype, "datetime")
        report = self.report.with_context(tz="Asia/Kathmandu")
        domain = report._get_query_domain(
            self.purchase_query, "2026-06-01", "2026-06-30"
        )
        self.assertEqual(
            domain,
            [
                ("state", "=", "purchase"),
                ("date_order", ">=", "2026-05-31 18:15:00"),
                ("date_order", "<", "2026-06-30 18:15:00"),
            ],
        )

    def test_date_domain_has_inclusive_bounds(self):
        self.assertEqual(self.account_move_date.ttype, "date")
        domain = self.report._get_query_domain(
            self.account_move_query, "2026-06-01", "2026-06-30"
        )
        self.assertEqual(
            domain,
            [
                ("state", "=", "posted"),
                ("date", ">=", "2026-06-01"),
                ("date", "<=", "2026-06-30"),
            ],
        )

    def test_additional_filter_precedes_date_clauses(self):
        callback_filter = [("company_id", "=", 7)]
        domain = self.report._get_query_domain(
            self.purchase_query,
            "2026-06-01",
            "2026-06-30",
            lambda query: callback_filter,
        )
        self.assertEqual(domain[:2], [("state", "=", "purchase"), *callback_filter])
        self.assertEqual(
            domain[2:],
            [
                ("date_order", ">=", "2026-06-01 00:00:00"),
                ("date_order", "<", "2026-07-01 00:00:00"),
            ],
        )
