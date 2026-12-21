"""Pure status rules for Target Alerts.

This file has no Odoo imports on purpose: the rules can be read, explained and
unit-tested on their own.

A watch compares one KPI value with a target:

* direction "lower"  -> lower values are better (for example purchase spend)
* direction "higher" -> higher values are better (for example orders received)

The tolerance creates an amber "watch" band beyond the target, measured as a
percentage of the target:

    lower is better, target 300,000, tolerance 10 %
        value <= 300,000            -> on_track
        300,000 < value <= 330,000  -> watch
        value > 330,000             -> off_track
"""

NO_DATA = "no_data"
ON_TRACK = "on_track"
WATCH = "watch"
OFF_TRACK = "off_track"

DIRECTIONS = ("lower", "higher")


def compute_watch_status(value, target, direction, tolerance_pct):
    """Return the status for one KPI value.

    value          -- the KPI value, or None when the report has no value
    target         -- the target value set by the user
    direction      -- "lower" or "higher" (which side of the target is good)
    tolerance_pct  -- size of the amber band as a percentage of the target
    """
    if direction not in DIRECTIONS:
        raise ValueError("direction must be 'lower' or 'higher'")
    if value is None:
        return NO_DATA

    tolerance = abs(target) * max(tolerance_pct or 0.0, 0.0) / 100.0

    if direction == "lower":
        if value <= target:
            return ON_TRACK
        if value <= target + tolerance:
            return WATCH
        return OFF_TRACK

    # direction == "higher"
    if value >= target:
        return ON_TRACK
    if value >= target - tolerance:
        return WATCH
    return OFF_TRACK


def deviation_ratio(value, target):
    """Return how far the value is from the target, as a fraction.

    0.43 means 43 % above the target, -0.10 means 10 % below it.
    Returns None when there is no value or the target is zero (no percentage
    can be calculated against zero).
    """
    if value is None or not target:
        return None
    return (value - target) / abs(target)


def should_alert(old_status, new_status):
    """Alert only when a KPI *becomes* off track.

    A KPI that stays off track on the next daily check does not create a new
    To-Do, so the responsible user is not reminded every day.
    """
    return new_status == OFF_TRACK and old_status != OFF_TRACK
