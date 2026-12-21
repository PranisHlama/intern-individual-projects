from collections import defaultdict
from collections.abc import Mapping


def calculate_pair_contributions(pair_values):
    """Calculate contributions and average prices; p0/p1 are None without quantity."""
    rows = []
    for (vendor_id, product_id, uom_id), values in pair_values.items():
        q0 = values.get("q0", 0.0)
        a0 = values.get("a0", 0.0)
        q1 = values.get("q1", 0.0)
        a1 = values.get("a1", 0.0)
        delta = a1 - a0

        if q0 > 0 and q1 > 0:
            p0 = a0 / q0
            p1 = a1 / q1
            volume = (q1 - q0) * (p0 + p1) / 2
            price = (p1 - p0) * (q0 + q1) / 2
            status = "continuing"
        elif q0 <= 0 and q1 > 0:
            volume = delta
            price = 0.0
            status = "new"
        elif q0 > 0 and q1 <= 0:
            volume = delta
            price = 0.0
            status = "lost"
        else:
            volume = delta
            price = 0.0
            status = "zero_quantity"

        p0 = a0 / q0 if q0 > 0 else None
        p1 = a1 / q1 if q1 > 0 else None
        rows.append(
            {
                "vendor_id": vendor_id,
                "product_id": product_id,
                "uom_id": uom_id,
                "q0": q0,
                "a0": a0,
                "p0": p0,
                "q1": q1,
                "a1": a1,
                "p1": p1,
                "delta": delta,
                "volume": volume,
                "price": price,
                "status": status,
            }
        )
    return rows


def rollup_contributions(pair_rows, dimension, labels=None, child_labels=None):
    """Roll up values; delta_ratio and share are fractions, not percentages."""
    if dimension not in ("vendor", "product"):
        raise ValueError("dimension must be 'vendor' or 'product'")

    dimension_field = f"{dimension}_id"
    child_dimension = "product" if dimension == "vendor" else "vendor"
    child_id_field = f"{child_dimension}_id"
    labels = labels or {}
    child_labels = child_labels or {}
    grouped = defaultdict(
        lambda: {
            "q0": 0.0,
            "a0": 0.0,
            "q1": 0.0,
            "a1": 0.0,
            "delta": 0.0,
            "volume": 0.0,
            "price": 0.0,
            "statuses": set(),
        }
    )
    for pair in pair_rows:
        group_id = pair[dimension_field]
        group = grouped[group_id]
        for field in ("q0", "a0", "q1", "a1", "delta", "volume", "price"):
            group[field] += pair[field]
        group["statuses"].add(pair["status"])

    total_value0 = sum(pair["a0"] for pair in pair_rows)
    total_value1 = sum(pair["a1"] for pair in pair_rows)
    total_delta = sum(pair["delta"] for pair in pair_rows)
    total_delta_zero = total_delta == 0
    rows = []
    for group_id, values in grouped.items():
        statuses = values.pop("statuses")
        status = next(iter(statuses)) if len(statuses) == 1 else "mixed"
        rows.append(
            {
                dimension_field: group_id,
                "label": "(none)"
                if not group_id
                else labels.get(group_id, str(group_id)),
                **values,
                "share": None
                if total_delta_zero
                else values["delta"] / total_delta,
                "status": status,
                "children": [],
            }
        )

    rows_by_group = {row[dimension_field]: row for row in rows}
    for pair in pair_rows:
        group_id = pair[dimension_field]
        child_id = pair[child_id_field]
        rows_by_group[group_id]["children"].append(
            {
                "id": child_id,
                "label": "(none)"
                if not child_id
                else child_labels.get(child_id, str(child_id)),
                **{
                    field: pair[field]
                    for field in (
                        "q0",
                        "a0",
                        "p0",
                        "q1",
                        "a1",
                        "p1",
                        "delta",
                        "volume",
                        "price",
                        "status",
                    )
                },
                "share": None
                if total_delta_zero
                else pair["delta"] / total_delta,
            }
        )

    def sort_key(row):
        label = row["label"]
        return (-abs(row["delta"]), str(label).casefold(), str(row[dimension_field]))

    rows.sort(key=sort_key)
    for row in rows:
        row["children"].sort(
            key=lambda child: (
                -abs(child["delta"]),
                str(child["label"]).casefold(),
                str(child["id"]),
            )
        )
    total = {
        "value0": total_value0,
        "value1": total_value1,
        "delta": total_delta,
        "delta_ratio": total_delta / total_value0 if total_value0 else None,
        "volume": sum(pair["volume"] for pair in pair_rows),
        "price": sum(pair["price"] for pair in pair_rows),
        "total_delta_zero": total_delta_zero,
    }
    return {
        "rows": rows,
        "total": total,
        "total_delta_zero": total_delta_zero,
        "warnings": [],
    }


def compute_contributions(pair_values, dimension, labels=None, child_labels=None):
    """Return contributions; delta_ratio and share are fractional values."""
    if labels is not None and not isinstance(labels, Mapping):
        raise TypeError("labels must be a mapping of record IDs to display names")
    return rollup_contributions(
        calculate_pair_contributions(pair_values), dimension, labels, child_labels
    )


def build_reconciliation_warnings(reconciliation):
    """Describe mismatched KPI and detail totals for each period."""
    warnings = []
    for item in reconciliation:
        if item["matches"]:
            continue
        line_total = item.get("line_total", item.get("grouped_count"))
        warnings.append(
            "period %s: line total %s does not match the KPI value %s"
            % (item["period_name"], line_total, item["kpi_value"])
        )
    return warnings
