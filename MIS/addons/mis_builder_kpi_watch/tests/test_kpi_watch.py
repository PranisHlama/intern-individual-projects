from psycopg2 import IntegrityError

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install")
class TestKpiWatch(TransactionCase):
    """June/July purchase data; same figures as the Explain Demo report.

    June (Previous Month): spend 2,610.50, 2 orders.
    July (This Month):     spend 3,455.75, 2 orders.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.unit = cls.env.ref("uom.product_uom_unit")
        cls.tax = cls.env["account.tax"].create(
            {
                "name": "KPI Watch Test Purchase 15%",
                "amount": 15,
                "amount_type": "percent",
                "type_tax_use": "purchase",
                "company_id": cls.company.id,
            }
        )
        cls.himalayan, cls.terai = cls.env["res.partner"].create(
            [
                {"name": "Himalayan Beans Supplier", "supplier_rank": 1},
                {"name": "Terai Packaging Supplier", "supplier_rank": 1},
            ]
        )
        products = []
        for name in ("Arabica Beans", "Paper Cups", "Espresso Cleaner", "Milk Frother"):
            template = cls.env["product.template"].create(
                {"name": name, "purchase_ok": True, "uom_id": cls.unit.id}
            )
            products.append(template.product_variant_id)
        arabica, cups, cleaner, frother = products

        cls._create_order(cls.himalayan, "2026-06-15 12:00:00", [(arabica, 100, 12.00), (cups, 40, 8.00)])
        cls._create_order(cls.terai, "2026-06-16 12:00:00", [(cups, 60, 7.50), (cleaner, 20, 15.00)])
        cls._create_order(cls.himalayan, "2026-07-15 12:00:00", [(arabica, 130, 13.50), (cups, 40, 8.00)])
        cls._create_order(cls.terai, "2026-07-16 12:00:00", [(cups, 90, 7.00), (frother, 5, 60.00)])

        purchase_model = cls.env["ir.model"]._get("purchase.order")

        def purchase_field(name):
            return cls.env["ir.model.fields"].search(
                [("model_id", "=", purchase_model.id), ("name", "=", name)], limit=1
            )

        cls.report = cls.env["mis.report"].create(
            {
                "name": "KPI Watch Test Report",
                "query_ids": [
                    Command.create(
                        {
                            "name": "purchases",
                            "model_id": purchase_model.id,
                            "field_ids": [Command.set([purchase_field("amount_total").id])],
                            "aggregate": "sum",
                            "date_field": purchase_field("date_order").id,
                            "domain": "[('state', 'in', ('purchase', 'done'))]",
                        }
                    )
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
                ],
            }
        )
        kpis = {kpi.name: kpi for kpi in cls.report.kpi_ids}
        cls.spend_kpi = kpis["monthly_purchase_spend"]
        cls.count_kpi = kpis["po_count"]
        cls.aov_kpi = kpis["average_order_value"]

        cls.instance = cls._create_instance(
            "KPI Watch Test Instance",
            [("Previous Month", "2026-06-01", "2026-06-30", 10), ("This Month", "2026-07-01", "2026-07-31", 20)],
        )
        cls.manager = cls.env["res.users"].create(
            {
                "name": "KPI Watch Manager",
                "login": "kpi_watch_manager",
                "group_ids": [
                    Command.set(
                        [
                            cls.env.ref("base.group_user").id,
                            cls.env.ref("account.group_account_manager").id,
                        ]
                    )
                ],
            }
        )

    @classmethod
    def _create_order(cls, vendor, date_order, lines):
        order = cls.env["purchase.order"].create(
            {
                "partner_id": vendor.id,
                "company_id": cls.company.id,
                "date_order": date_order,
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

    @classmethod
    def _create_instance(cls, name, periods):
        instance = cls.env["mis.report.instance"].create(
            {"name": name, "report_id": cls.report.id}
        )
        for period_name, date_from, date_to, sequence in periods:
            cls.env["mis.report.instance.period"].create(
                {
                    "name": period_name,
                    "report_instance_id": instance.id,
                    "mode": "fix",
                    "manual_date_from": date_from,
                    "manual_date_to": date_to,
                    "sequence": sequence,
                }
            )
        return instance

    def _watch(self, kpi, target, direction="lower", tolerance=10.0, instance=None):
        return self.env["mis.report.kpi.watch"].create(
            {
                "instance_id": (instance or self.instance).id,
                "kpi_id": kpi.id,
                "target": target,
                "direction": direction,
                "tolerance_pct": tolerance,
                "user_id": self.manager.id,
            }
        )

    def assertClose(self, actual, expected, tolerance=0.005):
        self.assertLessEqual(abs(actual - expected), tolerance)

    # ------------------------------------------------------------------

    def test_value_matches_report_current_period(self):
        watch = self._watch(self.spend_kpi, 5000)
        watch.action_check()
        self.assertClose(watch.value, 3455.75)
        self.assertEqual(watch.period_name, "This Month")
        self.assertEqual(watch.status, "on_track")
        self.assertFalse(watch.explanation)
        self.assertFalse(watch.activity_ids)

    def test_off_track_creates_todo_with_explanation(self):
        watch = self._watch(self.spend_kpi, 3000)
        watch.action_check()

        self.assertEqual(watch.status, "off_track")
        self.assertClose(watch.deviation_pct, 15.19, tolerance=0.01)
        self.assertIn("15.2% above the target of 3,000.00", watch.explanation)
        self.assertIn("Compared with Previous Month", watch.explanation)
        self.assertIn("Himalayan Beans Supplier", watch.explanation)
        self.assertIn("Suggested action:", watch.explanation)

        self.assertEqual(len(watch.activity_ids), 1)
        activity = watch.activity_ids
        self.assertEqual(activity.user_id, self.manager)
        self.assertEqual(activity.activity_type_id, self.env.ref("mail.mail_activity_data_todo"))
        self.assertIn("Monthly Purchase Spend", activity.summary)
        self.assertIn("Himalayan Beans Supplier", str(activity.note))

    def test_staying_off_track_does_not_alert_again(self):
        watch = self._watch(self.spend_kpi, 3000)
        watch.action_check()
        watch.action_check()
        self.assertEqual(watch.status, "off_track")
        self.assertEqual(len(watch.activity_ids), 1)

    def test_status_changes_and_new_alert_after_recovery(self):
        watch = self._watch(self.spend_kpi, 3400)  # 3,455.75 is within 3,400 + 10 %
        watch.action_check()
        self.assertEqual(watch.status, "watch")
        self.assertIn("(At risk)", watch.explanation)
        self.assertFalse(watch.activity_ids)

        watch.target = 4000
        watch.action_check()
        self.assertEqual(watch.status, "on_track")
        self.assertFalse(watch.explanation)

        watch.target = 3000
        watch.action_check()
        self.assertEqual(watch.status, "off_track")
        self.assertEqual(len(watch.activity_ids), 1)

        watch.target = 4000
        watch.action_check()
        watch.target = 3000
        watch.action_check()
        self.assertEqual(len(watch.activity_ids), 2)

    def test_status_change_is_logged_in_chatter(self):
        watch = self._watch(self.spend_kpi, 3000)
        # Odoo writes tracking messages just before commit. Finish the
        # "created" step first, as when a user saves the watch, then check.
        self.env.flush_all()
        self.env.cr.precommit.run()
        watch.action_check()
        self.env.flush_all()
        self.env.cr.precommit.run()
        watch.invalidate_recordset(["message_ids"])
        tracking_messages = watch.message_ids.filtered(
            lambda message: message.message_type == "tracking"
        )
        self.assertTrue(tracking_messages)
        self.assertIn("Off track", str(tracking_messages[0].body))

    def test_higher_is_better_count_kpi(self):
        watch = self._watch(self.count_kpi, 3, direction="higher")  # 2 < 2.7
        watch.action_check()
        self.assertEqual(watch.value, 2)
        self.assertEqual(watch.status, "off_track")
        self.assertIn("below the target", watch.explanation)
        self.assertIn("Compared with Previous Month", watch.explanation)
        self.assertEqual(len(watch.activity_ids), 1)

    def test_kpi_without_change_analysis_still_alerts(self):
        watch = self._watch(self.aov_kpi, 1000)
        watch.action_check()
        self.assertClose(watch.value, 1727.875)
        self.assertEqual(watch.status, "off_track")
        self.assertIn("does not support this KPI", watch.explanation)
        self.assertEqual(len(watch.activity_ids), 1)

    def test_single_period_and_no_period(self):
        june_only = self._create_instance(
            "KPI Watch June Only", [("June", "2026-06-01", "2026-06-30", 10)]
        )
        watch = self._watch(self.spend_kpi, 5000, instance=june_only)
        watch.action_check()
        self.assertClose(watch.value, 2610.50)
        self.assertEqual(watch.period_name, "June")

        no_period = self._create_instance("KPI Watch No Period", [])
        empty_watch = self._watch(self.spend_kpi, 5000, instance=no_period)
        empty_watch.action_check()
        self.assertEqual(empty_watch.status, "no_data")

    def test_kpi_from_another_report_is_rejected(self):
        other_report = self.env["mis.report"].create(
            {
                "name": "Other report",
                "kpi_ids": [Command.create({"name": "other", "description": "Other", "expression": "1"})],
            }
        )
        with self.assertRaises(ValidationError):
            self._watch(other_report.kpi_ids, 10)

    def test_same_kpi_cannot_be_watched_twice(self):
        self._watch(self.spend_kpi, 3000)
        with self.assertRaises(IntegrityError), mute_logger("odoo.sql_db"), self.env.cr.savepoint():
            self._watch(self.spend_kpi, 4000)
            self.env.flush_all()

    def test_negative_tolerance_is_rejected(self):
        with self.assertRaises(ValidationError):
            self._watch(self.spend_kpi, 3000, tolerance=-1)

    def test_cron_checks_active_watches_only(self):
        active_watch = self._watch(self.spend_kpi, 3000)
        archived_watch = self._watch(self.count_kpi, 3, direction="higher")
        archived_watch.active = False

        self.env["mis.report.kpi.watch"]._cron_check_all()

        self.assertEqual(active_watch.status, "off_track")
        self.assertTrue(active_watch.last_check)
        self.assertEqual(archived_watch.status, "no_data")
        self.assertFalse(archived_watch.last_check)

    def test_report_button_opens_its_watches(self):
        watch = self._watch(self.spend_kpi, 3000)
        action = self.instance.action_open_kpi_watch()
        self.assertEqual(action["res_model"], "mis.report.kpi.watch")
        self.assertEqual(self.env["mis.report.kpi.watch"].search(action["domain"]), watch)
        self.assertEqual(self.instance.kpi_watch_count, 1)
