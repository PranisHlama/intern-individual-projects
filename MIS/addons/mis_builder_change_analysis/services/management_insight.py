from collections.abc import Mapping
from math import isfinite


_MATERIAL_CHANGE_RATIO = 0.01
_MATERIAL_CONTRIBUTION_SHARE = 0.20
_ROUNDING_TOLERANCE = 0.005


def _finite_number(value):
    if value is None or isinstance(value, (bool, str)):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if isfinite(number) else None


def _unavailable_insight(kpi_label):
    kpi_label = str(kpi_label or "This KPI")
    return {
        "summary": (
            "Analysis data for %s is incomplete or inconsistent, so a reliable "
            "management insight is not available." % kpi_label
        ),
        "main_contributor": None,
        "key_factor": {"label": "Not available", "value": None},
        "recommended_action": (
            "Check the selected periods and source data, then run Change Analysis again."
        ),
        "reliable": False,
    }


def _is_material_change(delta, value0, value1):
    if abs(delta) <= _ROUNDING_TOLERANCE:
        return False
    scale = max(abs(value0), abs(value1))
    return not scale or abs(delta) / scale >= _MATERIAL_CHANGE_RATIO


def build_management_insight(data, kpi_label):
    """Derive a concise management summary from the existing contribution payload."""
    if not isinstance(data, Mapping):
        return _unavailable_insight(kpi_label)

    kind = data.get("kind")
    total = data.get("total")
    periods = data.get("periods")
    rows = data.get("rows")
    if (
        kind not in ("amount", "count")
        or not isinstance(total, Mapping)
        or not isinstance(periods, (list, tuple))
        or len(periods) != 2
        or not isinstance(rows, (list, tuple))
    ):
        return _unavailable_insight(kpi_label)

    value0 = _finite_number(total.get("value0"))
    value1 = _finite_number(total.get("value1"))
    delta = _finite_number(total.get("delta"))
    if value0 is None or value1 is None or delta is None:
        return _unavailable_insight(kpi_label)
    if abs((value1 - value0) - delta) > _ROUNDING_TOLERANCE:
        return _unavailable_insight(kpi_label)

    effects = {}
    if kind == "amount":
        effects = {
            "volume": _finite_number(total.get("volume")),
            "price": _finite_number(total.get("price")),
        }
        if any(value is None for value in effects.values()):
            return _unavailable_insight(kpi_label)
        if abs(sum(effects.values()) - delta) > max(
            _ROUNDING_TOLERANCE, abs(delta) * 0.000001
        ):
            return _unavailable_insight(kpi_label)

    warnings = data.get("warnings", [])
    reconciliation = data.get("reconciliation", [])
    if (
        not isinstance(warnings, (list, tuple))
        or warnings
        or not isinstance(reconciliation, (list, tuple))
        or len(reconciliation) != 2
        or any(
            not isinstance(item, Mapping) or item.get("matches") is not True
            for item in reconciliation
        )
    ):
        return _unavailable_insight(kpi_label)

    valid_rows = []
    for row in rows:
        if not isinstance(row, Mapping):
            return _unavailable_insight(kpi_label)
        row_delta = _finite_number(row.get("delta"))
        if row_delta is None or not isinstance(row.get("label"), str):
            return _unavailable_insight(kpi_label)
        share = _finite_number(row.get("share"))
        valid_rows.append((row, row_delta, share))

    row_delta_total = sum(row_delta for _row, row_delta, _share in valid_rows)
    if abs(row_delta_total - delta) > max(
        _ROUNDING_TOLERANCE, abs(delta) * 0.000001
    ):
        return _unavailable_insight(kpi_label)

    largest = max(
        valid_rows,
        key=lambda item: (
            abs(item[1]),
            str(item[0].get("label", "")).casefold(),
        ),
        default=None,
    )
    main_contributor = None
    if largest and largest[1] != 0:
        row, row_delta, share = largest
        main_contributor = {
            "label": row["label"],
            "delta": row_delta,
            "direction": "increased" if row_delta > 0 else "decreased",
            "status": row.get("status"),
            "share": share,
            "dimension": data.get("dimension"),
        }

    if kind == "count":
        key_factor = {"label": "Not available", "value": None}
    elif abs(effects["volume"]) > abs(effects["price"]) + _ROUNDING_TOLERANCE:
        key_factor = {"label": "Volume effect", "value": effects["volume"]}
    elif abs(effects["price"]) > abs(effects["volume"]) + _ROUNDING_TOLERANCE:
        key_factor = {"label": "Price effect", "value": effects["price"]}
    else:
        key_factor = {"label": "Similar impact", "value": None}

    material = _is_material_change(delta, value0, value1)
    direction = "increased" if delta > 0 else "decreased"
    if not material:
        summary = "No meaningful change was detected in %s between the selected periods." % (
            kpi_label
        )
        recommendation = "No major action is required; continue monitoring."
    else:
        summary = "%s %s between the selected periods." % (
            kpi_label,
            direction,
        )
        details = []
        if kind == "amount":
            if key_factor["label"] in ("Volume effect", "Price effect"):
                details.append(
                    "The larger measured factor was the %s effect"
                    % key_factor["label"].split()[0].lower()
                )
            else:
                details.append("Volume and price effects had a similar impact")
        else:
            details.append(
                "This order-count analysis does not separate volume and price effects"
            )
        if main_contributor:
            details.append(
                "The largest contributor by absolute change was %s"
                % main_contributor["label"]
            )
        summary += " " + ". ".join(details) + "."

        significant_statuses = []
        if delta:
            significant_statuses = [
                (row, row_delta)
                for row, row_delta, share in valid_rows
                if share is not None
                and abs(share) >= _MATERIAL_CONTRIBUTION_SHARE
                and (
                    (row.get("status") == "new" and row_delta > 0)
                    or (row.get("status") == "lost" and row_delta < 0)
                )
            ]
        new_contributor = next(
            (
                row
                for row, row_delta in significant_statuses
                if row.get("status") == "new" and row_delta > 0
            ),
            None,
        )
        lost_contributor = next(
            (
                row
                for row, row_delta in significant_statuses
                if row.get("status") == "lost" and row_delta < 0
            ),
            None,
        )
        if new_contributor:
            contributor_type = (
                "supplier" if data.get("dimension") == "vendor" else "product"
            )
            recommendation = (
                "Evaluate the new %s and confirm its business requirement."
                % contributor_type
            )
        elif lost_contributor:
            contributor_type = (
                "supplier" if data.get("dimension") == "vendor" else "product"
            )
            recommendation = (
                "Investigate whether the previous %s was discontinued or replaced."
                % contributor_type
            )
        elif kind == "amount" and key_factor["label"] == "Price effect":
            if effects["price"] > 0:
                recommendation = (
                    "Review supplier pricing and consider negotiating better rates."
                )
            else:
                recommendation = (
                    "Review whether the lower prices are sustainable and maintain "
                    "required quality and service."
                )
        elif kind == "amount" and key_factor["label"] == "Volume effect":
            if effects["volume"] > 0:
                recommendation = (
                    "Review purchase quantities and verify them against current demand."
                )
            else:
                recommendation = (
                    "Check whether lower purchase quantities could affect stock availability."
                )
        elif kind == "amount" and delta < 0:
            recommendation = (
                "Review whether the spending reduction could affect stock availability "
                "or planned operations."
            )
        elif kind == "amount":
            recommendation = (
                "Compare the spending change with approved demand and purchasing plans."
            )
        else:
            recommendation = (
                "Review the order-count change with the purchasing team and confirm "
                "it matches planned activity."
            )

    return {
        "summary": summary,
        "main_contributor": main_contributor,
        "key_factor": key_factor,
        "recommended_action": recommendation,
        "reliable": True,
    }
