import random
import unittest

from ..services.contribution import (
    build_reconciliation_warnings,
    calculate_pair_contributions,
    compute_contributions,
)


class TestContributionMath(unittest.TestCase):
    def setUp(self):
        self.pairs = {
            (1, 10, 1): {"q0": 100, "a0": 1380, "q1": 130, "a1": 2018.25},
            (1, 11, 1): {"q0": 40, "a0": 368, "q1": 40, "a1": 368},
            (2, 11, 1): {"q0": 60, "a0": 517.5, "q1": 90, "a1": 724.5},
            (2, 12, 1): {"q0": 20, "a0": 345, "q1": 0, "a1": 0},
            (2, 13, 1): {"q0": 0, "a0": 0, "q1": 5, "a1": 345},
        }
        self.vendor_names = {1: "Himalayan", 2: "Terai"}
        self.product_names = {
            10: "Arabica",
            11: "Cups",
            12: "Espresso Cleaner",
            13: "Frother",
        }

    def assertClose(self, actual, expected):
        self.assertLessEqual(abs(actual - expected), 0.005)

    def test_pair_oracle(self):
        actual = {
            (row["vendor_id"], row["product_id"]): row
            for row in calculate_pair_contributions(self.pairs)
        }
        expected = {
            (1, 10): (638.25, 439.875, 198.375, "continuing"),
            (1, 11): (0, 0, 0, "continuing"),
            (2, 11): (207, 250.125, -43.125, "continuing"),
            (2, 12): (-345, -345, 0, "lost"),
            (2, 13): (345, 345, 0, "new"),
        }
        for key, (delta, volume, price, status) in expected.items():
            with self.subTest(pair=key):
                row = actual[key]
                self.assertClose(row["delta"], delta)
                self.assertClose(row["volume"], volume)
                self.assertClose(row["price"], price)
                self.assertEqual(row["status"], status)
        self.assertAlmostEqual(actual[(1, 10)]["p0"], 13.8, delta=0.0005)
        self.assertAlmostEqual(actual[(1, 10)]["p1"], 15.525, delta=0.0005)
        self.assertIsNone(actual[(2, 12)]["p1"])
        self.assertIsNone(actual[(2, 13)]["p0"])

    def test_vendor_rollup_oracle(self):
        result = compute_contributions(
            self.pairs, "vendor", self.vendor_names, self.product_names
        )
        rows = {row["label"]: row for row in result["rows"]}
        self.assertClose(rows["Himalayan"]["delta"], 638.25)
        self.assertClose(rows["Himalayan"]["volume"], 439.875)
        self.assertClose(rows["Himalayan"]["price"], 198.375)
        himalayan_children = {
            child["label"]: child for child in rows["Himalayan"]["children"]
        }
        self.assertEqual(set(himalayan_children), {"Arabica", "Cups"})
        for field, expected in {
            "delta": 638.25,
            "volume": 439.875,
            "price": 198.375,
            "p0": 13.8,
            "p1": 15.525,
        }.items():
            tolerance = 0.0005 if field.startswith("p") else 0.005
            self.assertLessEqual(
                abs(himalayan_children["Arabica"][field] - expected), tolerance
            )
        self.assertEqual(himalayan_children["Arabica"]["status"], "continuing")
        self.assertClose(rows["Terai"]["delta"], 207)
        self.assertClose(rows["Terai"]["volume"], 250.125)
        self.assertClose(rows["Terai"]["price"], -43.125)
        terai_children = rows["Terai"]["children"]
        self.assertEqual(
            [child["label"] for child in terai_children],
            ["Espresso Cleaner", "Frother", "Cups"],
        )
        for field, expected in {
            "delta": 207,
            "volume": 250.125,
            "price": -43.125,
            "p0": 8.625,
            "p1": 8.05,
        }.items():
            tolerance = 0.0005 if field.startswith("p") else 0.005
            self.assertLessEqual(
                abs(terai_children[2][field] - expected), tolerance
            )
        self.assertEqual(terai_children[0]["status"], "lost")
        self.assertIsNone(terai_children[0]["p1"])
        self.assertEqual(terai_children[1]["status"], "new")
        self.assertIsNone(terai_children[1]["p0"])
        for parent in rows.values():
            for field in ("delta", "volume", "price"):
                self.assertClose(
                    sum(child[field] for child in parent["children"]),
                    parent[field],
                )

    def test_product_rollup_oracle(self):
        result = compute_contributions(
            self.pairs, "product", self.product_names, self.vendor_names
        )
        rows = {row["label"]: row for row in result["rows"]}
        self.assertClose(rows["Arabica"]["delta"], 638.25)
        self.assertClose(rows["Cups"]["delta"], 207)
        self.assertClose(rows["Cups"]["volume"], 250.125)
        self.assertClose(rows["Cups"]["price"], -43.125)
        cups_children = rows["Cups"]["children"]
        self.assertEqual(
            [child["label"] for child in cups_children], ["Terai", "Himalayan"]
        )
        self.assertClose(cups_children[0]["delta"], 207)
        self.assertClose(cups_children[1]["delta"], 0)
        for field in ("delta", "volume", "price"):
            self.assertClose(
                sum(child[field] for child in cups_children),
                rows["Cups"][field],
            )
        self.assertClose(rows["Espresso Cleaner"]["delta"], -345)
        self.assertClose(rows["Frother"]["delta"], 345)

    def test_total_oracle(self):
        total = compute_contributions(self.pairs, "vendor")["total"]
        for field, expected in {
            "value0": 2610.5,
            "value1": 3455.75,
            "delta": 845.25,
            "volume": 690,
            "price": 155.25,
            "delta_ratio": 845.25 / 2610.50,
        }.items():
            with self.subTest(field=field):
                tolerance = 0.0001 if field == "delta_ratio" else 0.005
                self.assertLessEqual(abs(total[field] - expected), tolerance)

    def test_continuing_pair_identity_for_fixed_random_cases(self):
        randomizer = random.Random(202606)
        for _ in range(100):
            q0 = randomizer.uniform(0.1, 500)
            q1 = randomizer.uniform(0.1, 500)
            p0 = randomizer.uniform(0.01, 100)
            p1 = randomizer.uniform(0.01, 100)
            row = calculate_pair_contributions(
                {(1, 1, 1): {"q0": q0, "a0": q0 * p0, "q1": q1, "a1": q1 * p1}}
            )[0]
            self.assertClose(row["volume"] + row["price"], row["delta"])

    def test_empty_periods_produce_empty_rows_and_zero_totals(self):
        result = compute_contributions({}, "vendor")
        self.assertEqual(result["rows"], [])
        self.assertEqual(
            result["total"],
            {
                "value0": 0,
                "value1": 0,
                "delta": 0,
                "delta_ratio": None,
                "volume": 0,
                "price": 0,
                "total_delta_zero": True,
            },
        )
        self.assertTrue(result["total_delta_zero"])

    def test_zero_total_delta_has_none_shares(self):
        result = compute_contributions(
            {
                (1, 1, 1): {"q0": 1, "a0": 10, "q1": 1, "a1": 11},
                (2, 1, 1): {"q0": 1, "a0": 10, "q1": 1, "a1": 9},
            },
            "vendor",
        )
        self.assertTrue(result["total_delta_zero"])
        self.assertTrue(all(row["share"] is None for row in result["rows"]))

    def test_mixed_status_rollup_and_sorting(self):
        result = compute_contributions(
            {
                (1, 1, 1): {"q0": 1, "a0": 10, "q1": 1, "a1": 12},
                (1, 2, 1): {"q0": 1, "a0": 20, "q1": 0, "a1": 0},
                (2, 3, 1): {"q0": 1, "a0": 30, "q1": 0, "a1": 0},
                (3, 4, 1): {"q0": 1, "a0": 5, "q1": 1, "a1": 7},
            },
            "vendor",
            {1: "Alpha", 2: "Beta", 3: "Gamma"},
        )
        self.assertEqual(result["rows"][0]["label"], "Beta")
        self.assertEqual(result["rows"][0]["status"], "lost")
        self.assertEqual(result["rows"][1]["label"], "Alpha")
        self.assertEqual(result["rows"][1]["status"], "mixed")

    def test_empty_dimension_group_uses_none_label_and_false_id(self):
        result = compute_contributions(
            {(False, 10, 1): {"q0": 1, "a0": 10, "q1": 2, "a1": 20}},
            "vendor",
            {10: "Arabica"},
            {10: "Arabica"},
        )
        self.assertEqual(result["rows"][0]["vendor_id"], False)
        self.assertEqual(result["rows"][0]["label"], "(none)")
        self.assertEqual(result["rows"][0]["children"][0]["id"], 10)
        self.assertEqual(result["rows"][0]["children"][0]["label"], "Arabica")

    def test_build_reconciliation_warnings(self):
        warnings = build_reconciliation_warnings(
            [
                {
                    "period_name": "June",
                    "line_total": 10.0,
                    "kpi_value": 10.0,
                    "matches": True,
                },
                {
                    "period_name": "July",
                    "line_total": 12.5,
                    "kpi_value": 13.0,
                    "matches": False,
                },
                {
                    "period_name": "August",
                    "grouped_count": 2,
                    "kpi_value": 3,
                    "matches": False,
                },
            ]
        )
        self.assertEqual(
            warnings,
            [
                "period July: line total 12.5 does not match the KPI value 13.0",
                "period August: line total 2 does not match the KPI value 3",
            ],
        )
