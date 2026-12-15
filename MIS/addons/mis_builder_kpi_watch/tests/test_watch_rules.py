import unittest

from ..services.watch_rules import (
    NO_DATA,
    OFF_TRACK,
    ON_TRACK,
    WATCH,
    compute_watch_status,
    deviation_ratio,
    should_alert,
)


class TestWatchRules(unittest.TestCase):
    def test_lower_is_better_bands(self):
        # target 300,000 with a 10 % tolerance: watch band is 300,000-330,000
        self.assertEqual(compute_watch_status(250_000, 300_000, "lower", 10), ON_TRACK)
        self.assertEqual(compute_watch_status(300_000, 300_000, "lower", 10), ON_TRACK)
        self.assertEqual(compute_watch_status(315_000, 300_000, "lower", 10), WATCH)
        self.assertEqual(compute_watch_status(330_000, 300_000, "lower", 10), WATCH)
        self.assertEqual(compute_watch_status(428_800, 300_000, "lower", 10), OFF_TRACK)

    def test_higher_is_better_bands(self):
        # target 20 with a 10 % tolerance: watch band is 18-20
        self.assertEqual(compute_watch_status(25, 20, "higher", 10), ON_TRACK)
        self.assertEqual(compute_watch_status(20, 20, "higher", 10), ON_TRACK)
        self.assertEqual(compute_watch_status(18, 20, "higher", 10), WATCH)
        self.assertEqual(compute_watch_status(17.9, 20, "higher", 10), OFF_TRACK)

    def test_zero_tolerance_has_no_watch_band(self):
        self.assertEqual(compute_watch_status(100.01, 100, "lower", 0), OFF_TRACK)
        self.assertEqual(compute_watch_status(99.99, 100, "higher", 0), OFF_TRACK)

    def test_negative_tolerance_is_treated_as_zero(self):
        self.assertEqual(compute_watch_status(101, 100, "lower", -5), OFF_TRACK)

    def test_missing_value_is_no_data(self):
        self.assertEqual(compute_watch_status(None, 100, "lower", 10), NO_DATA)

    def test_unknown_direction_is_rejected(self):
        with self.assertRaises(ValueError):
            compute_watch_status(1, 1, "sideways", 10)

    def test_deviation_ratio(self):
        self.assertAlmostEqual(deviation_ratio(428_800, 300_000), 0.429333, places=6)
        self.assertAlmostEqual(deviation_ratio(18, 20), -0.1)
        self.assertIsNone(deviation_ratio(None, 20))
        self.assertIsNone(deviation_ratio(5, 0))

    def test_alert_only_when_becoming_off_track(self):
        self.assertTrue(should_alert("no_data", OFF_TRACK))
        self.assertTrue(should_alert(ON_TRACK, OFF_TRACK))
        self.assertTrue(should_alert(WATCH, OFF_TRACK))
        self.assertFalse(should_alert(OFF_TRACK, OFF_TRACK))
        self.assertFalse(should_alert(ON_TRACK, WATCH))
        self.assertFalse(should_alert(OFF_TRACK, ON_TRACK))
