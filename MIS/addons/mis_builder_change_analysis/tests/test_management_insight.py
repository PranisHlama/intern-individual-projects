import unittest

from ..services.management_insight import build_management_insight


def _data(
    *,
    kind="amount",
    value0=100,
    value1=120,
    volume=12,
    price=8,
    rows=None,
    dimension="vendor",
    warnings=None,
    reconciliation=None,
):
    if rows is None:
        delta = value1 - value0
        rows = (
            [
                {
                    "label": "Supplier",
                    "delta": delta,
                    "share": 1,
                    "status": "continuing",
                }
            ]
            if delta
            else []
        )
    return {
        "kind": kind,
        "dimension": dimension,
        "periods": [{"name": "Previous"}, {"name": "Current"}],
        "total": {
            "value0": value0,
            "value1": value1,
            "delta": value1 - value0,
            **({"volume": volume, "price": price} if kind == "amount" else {}),
        },
        "rows": rows,
        "warnings": warnings or [],
        "reconciliation": reconciliation
        if reconciliation is not None
        else [{"matches": True}, {"matches": True}],
    }


class TestManagementInsight(unittest.TestCase):
    def test_positive_volume_effect_recommends_demand_review(self):
        data = _data(volume=15, price=5)

        insight = build_management_insight(data, "Purchase Spend")

        self.assertEqual(insight["key_factor"], {"label": "Volume effect", "value": 15})
        self.assertIn("verify them against current demand", insight["recommended_action"])

    def test_positive_price_effect_recommends_supplier_pricing_review(self):
        data = _data(volume=5, price=15)

        insight = build_management_insight(data, "Purchase Spend")

        self.assertEqual(insight["key_factor"], {"label": "Price effect", "value": 15})
        self.assertIn("supplier pricing", insight["recommended_action"])

    def test_negative_volume_effect_recommends_availability_review(self):
        data = _data(value0=120, value1=100, volume=-15, price=-5)

        insight = build_management_insight(data, "Purchase Spend")

        self.assertEqual(insight["key_factor"]["label"], "Volume effect")
        self.assertIn("stock availability", insight["recommended_action"])

    def test_negative_price_effect_recommends_sustainability_review(self):
        data = _data(value0=120, value1=100, volume=-5, price=-15)

        insight = build_management_insight(data, "Purchase Spend")

        self.assertEqual(insight["key_factor"]["label"], "Price effect")
        self.assertIn("lower prices are sustainable", insight["recommended_action"])

    def test_significant_new_contributor_uses_selected_dimension(self):
        data = _data(
            rows=[
                {
                    "label": "New product",
                    "delta": 8,
                    "share": 0.4,
                    "status": "new",
                },
                {
                    "label": "Existing product",
                    "delta": 12,
                    "share": 0.6,
                    "status": "continuing",
                },
            ],
            dimension="product",
        )

        insight = build_management_insight(data, "Purchase Spend")

        self.assertEqual(insight["main_contributor"]["label"], "Existing product")
        self.assertIn("new product", insight["recommended_action"])

    def test_significant_lost_contributor_recommends_investigation(self):
        data = _data(
            value0=120,
            value1=100,
            volume=-12,
            price=-8,
            rows=[
                {
                    "label": "Previous supplier",
                    "delta": -8,
                    "share": 0.4,
                    "status": "lost",
                },
                {
                    "label": "Continuing supplier",
                    "delta": -12,
                    "share": 0.6,
                    "status": "continuing",
                },
            ],
        )

        insight = build_management_insight(data, "Purchase Spend")

        self.assertIn("discontinued or replaced", insight["recommended_action"])

    def test_small_change_recommends_monitoring(self):
        data = _data(value0=1000, value1=1005, volume=3, price=2)

        insight = build_management_insight(data, "Purchase Spend")

        self.assertIn("No meaningful change", insight["summary"])
        self.assertEqual(
            insight["recommended_action"],
            "No major action is required; continue monitoring.",
        )

    def test_missing_empty_and_inconsistent_data_do_not_get_recommendations(self):
        missing = build_management_insight(None, "Purchase Spend")
        empty = build_management_insight({}, "Purchase Spend")
        inconsistent = build_management_insight(
            _data(warnings=["mixed currencies: amounts are not converted"]),
            "Purchase Spend",
        )

        for insight in (missing, empty, inconsistent):
            with self.subTest(insight=insight):
                self.assertFalse(insight["reliable"])
                self.assertIsNone(insight["main_contributor"])
                self.assertIn("Check the selected periods", insight["recommended_action"])

    def test_count_kpi_does_not_invent_price_or_volume_effects(self):
        data = _data(
            kind="count",
            value0=2,
            value1=3,
            rows=[
                {
                    "label": "Supplier",
                    "delta": 1,
                    "share": 1,
                    "status": "continuing",
                }
            ],
        )

        insight = build_management_insight(data, "Purchase Order Count")

        self.assertEqual(insight["key_factor"]["label"], "Not available")
        self.assertIn("order-count change", insight["recommended_action"])

    def test_non_finite_data_is_rejected(self):
        data = _data(volume=float("nan"))

        insight = build_management_insight(data, "Purchase Spend")

        self.assertFalse(insight["reliable"])


if __name__ == "__main__":
    unittest.main()
