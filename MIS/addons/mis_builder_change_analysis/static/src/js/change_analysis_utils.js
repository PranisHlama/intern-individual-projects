/** @odoo-module **/

const amountFormatter = new Intl.NumberFormat("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
});
const percentFormatter = new Intl.NumberFormat("en-US", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
});
const integerFormatter = new Intl.NumberFormat("en-US", {
    maximumFractionDigits: 0,
});
const productNameOverrides = {
    "Arabica Beans (kg)": "Beans",
    "Espresso Cleaner (bottle)": "Espresso Cleaner",
    "Paper Cups (box)": "Paper Cups",
};

export function formatAmount(value) {
    return amountFormatter.format(value || 0);
}

export function formatProductName(name) {
    return Object.hasOwn(productNameOverrides, name) ? productNameOverrides[name] : name;
}

export function formatChangeAnalysisDataLabels(data, dimension) {
    const productRows = dimension === "product";
    const insight = data.management_insight;
    const contributorName = insight?.main_contributor?.label;
    return {
        ...data,
        rows: (data.rows || []).map((row) => ({
            ...row,
            label: productRows ? formatProductName(row.label) : row.label,
            children: row.children.map((child) => ({
                ...child,
                label: productRows ? child.label : formatProductName(child.label),
            })),
        })),
        management_insight: insight
            ? {
                  ...insight,
                  summary:
                      productRows && contributorName
                          ? insight.summary
                                .split(contributorName)
                                .join(formatProductName(contributorName))
                          : insight.summary,
                  main_contributor: insight.main_contributor
                      ? {
                            ...insight.main_contributor,
                            label: productRows
                                ? formatProductName(contributorName)
                                : contributorName,
                        }
                      : null,
              }
            : insight,
    };
}

export function formatCount(value) {
    return integerFormatter.format(value || 0);
}

export function formatSignedAmount(value) {
    return `${value < 0 ? "-" : "+"}${formatAmount(Math.abs(value || 0))}`;
}

export function formatSignedCount(value) {
    return `${value < 0 ? "-" : "+"}${formatCount(Math.abs(value || 0))}`;
}

export function formatSignedPercent(value) {
    return `${value < 0 ? "-" : "+"}${percentFormatter.format(Math.abs(value || 0) * 100)}%`;
}

export function buildHeadline(data, kpiLabel) {
    if (!data) {
        return "";
    }

    const isCount = data.kind === "count";
    const format = isCount ? formatCount : formatAmount;
    const formatSigned = isCount ? formatSignedCount : formatSignedAmount;
    const { value0, value1, delta, delta_ratio: deltaRatio } = data.total;
    let headline;

    if (delta === 0) {
        headline = `${kpiLabel} was unchanged (${format(value0)} to ${format(value1)}).`;
    } else {
        const direction = delta > 0 ? "rose" : "fell";
        const percent = deltaRatio === null ? "" : ` (${formatSignedPercent(deltaRatio)})`;
        headline = `${kpiLabel} ${direction} by ${format(Math.abs(delta))}${percent}, from ${format(value0)} to ${format(value1)}.`;
    }

    if (!isCount) {
        headline += ` Volume effect ${formatSignedAmount(data.total.volume)}, price effect ${formatSignedAmount(data.total.price)}.`;
    }

    const largest = data.rows?.[0];
    if (!largest || largest.delta === 0) {
        return headline;
    }
    if (largest.share === null) {
        return `${headline} Largest movement: ${largest.label} (${formatSigned(largest.delta)}).`;
    }
    const status = ["new", "lost"].includes(largest.status) ? `${largest.status} ` : "";
    const share = largest.share < 0
        ? formatSignedPercent(largest.share)
        : `${percentFormatter.format(largest.share * 100)}%`;
    return `${headline} Largest contributor: ${largest.label} (${status}${formatSigned(largest.delta)}, ${share} of the change).`;
}
