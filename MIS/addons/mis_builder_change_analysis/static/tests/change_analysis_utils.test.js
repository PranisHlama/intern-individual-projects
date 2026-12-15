/** @odoo-module **/

import { expect, test } from "@odoo/hoot";
import {
    buildHeadline,
    formatChangeAnalysisDataLabels,
    formatProductName,
} from "../src/js/change_analysis_utils";

test("product names are simplified for display", () => {
    expect(formatProductName("Arabica Beans (kg)")).toBe("Beans");
    expect(formatProductName("Espresso Cleaner (bottle)")).toBe("Espresso Cleaner");
    expect(formatProductName("Milk Frother")).toBe("Milk Frother");
    expect(formatProductName("Paper Cups (box)")).toBe("Paper Cups");
    expect(formatProductName("Other product")).toBe("Other product");
});

test("product and vendor views simplify only product contributor labels", () => {
    const data = {
        rows: [
            {
                label: "Arabica Beans (kg)",
                delta: 25,
                children: [{ label: "Vendor" }],
            },
            {
                label: "Vendor",
                delta: 10,
                children: [{ label: "Espresso Cleaner (bottle)" }],
            },
        ],
    };
    const productView = formatChangeAnalysisDataLabels(data, "product");
    const vendorView = formatChangeAnalysisDataLabels(data, "vendor");

    expect(productView.rows[0].label).toBe("Beans");
    expect(productView.rows[0].children[0].label).toBe("Vendor");
    expect(vendorView.rows[1].label).toBe("Vendor");
    expect(vendorView.rows[1].children[0].label).toBe("Espresso Cleaner");
    expect(productView.rows[0].delta).toBe(25);
    expect(data.rows[0].label).toBe("Arabica Beans (kg)");
});

test("management insight contributor follows the selected display dimension", () => {
    const data = {
        rows: [],
        management_insight: {
            summary: "The largest contributor by absolute change was Arabica Beans (kg).",
            main_contributor: {
                label: "Arabica Beans (kg)",
                delta: 25,
            },
        },
    };

    const productView = formatChangeAnalysisDataLabels(data, "product");
    const vendorView = formatChangeAnalysisDataLabels(data, "vendor");

    expect(productView.management_insight.main_contributor.label).toBe("Beans");
    expect(productView.management_insight.summary).toBe(
        "The largest contributor by absolute change was Beans."
    );
    expect(vendorView.management_insight.main_contributor.label).toBe(
        "Arabica Beans (kg)"
    );
    expect(vendorView.management_insight.summary).toBe(
        "The largest contributor by absolute change was Arabica Beans (kg)."
    );
    expect(data.management_insight.main_contributor.label).toBe(
        "Arabica Beans (kg)"
    );
});

test("amount headline matches the Explain Demo target", () => {
    const data = {
        kind: "amount",
        total: {
            value0: 2610.5,
            value1: 3455.75,
            delta: 845.25,
            delta_ratio: 845.25 / 2610.5,
            volume: 690,
            price: 155.25,
        },
        rows: [
            {
                label: "Himalayan Beans Supplier",
                status: "continuing",
                delta: 638.25,
                share: 638.25 / 845.25,
            },
        ],
    };
    expect(buildHeadline(data, "Monthly Purchase Spend")).toBe(
        "Monthly Purchase Spend rose by 845.25 (+32.4%), from 2,610.50 to 3,455.75. Volume effect +690.00, price effect +155.25. Largest contributor: Himalayan Beans Supplier (+638.25, 75.5% of the change)."
    );
});

test("amount headline describes a decrease", () => {
    const data = {
        kind: "amount",
        total: {
            value0: 200,
            value1: 100,
            delta: -100,
            delta_ratio: -0.5,
            volume: -100,
            price: 0,
        },
        rows: [{ label: "Supplier", status: "lost", delta: -100, share: 1 }],
    };
    expect(buildHeadline(data, "Spend")).toBe(
        "Spend fell by 100.00 (-50.0%), from 200.00 to 100.00. Volume effect -100.00, price effect +0.00. Largest contributor: Supplier (lost -100.00, 100.0% of the change)."
    );
});

test("zero changes omit the largest contributor", () => {
    const data = {
        kind: "amount",
        total: {
            value0: 10,
            value1: 10,
            delta: 0,
            delta_ratio: 0,
            volume: 0,
            price: 0,
        },
        rows: [{ label: "Unchanged", delta: 0, share: null }],
    };
    expect(buildHeadline(data, "Spend")).toBe(
        "Spend was unchanged (10.00 to 10.00). Volume effect +0.00, price effect +0.00."
    );
});

test("null delta ratio omits the percent", () => {
    const data = {
        kind: "amount",
        total: {
            value0: 0,
            value1: 25,
            delta: 25,
            delta_ratio: null,
            volume: 25,
            price: 0,
        },
        rows: [],
    };
    expect(buildHeadline(data, "Spend")).toBe(
        "Spend rose by 25.00, from 0.00 to 25.00. Volume effect +25.00, price effect +0.00."
    );
});

test("count headline formats integer values", () => {
    const data = {
        kind: "count",
        total: {
            value0: 1000,
            value1: 1250,
            delta: 250,
            delta_ratio: 0.25,
        },
        rows: [{ label: "Supplier", status: "new", delta: 250, share: 1 }],
    };
    expect(buildHeadline(data, "Purchase Orders")).toBe(
        "Purchase Orders rose by 250 (+25.0%), from 1,000 to 1,250. Largest contributor: Supplier (new +250, 100.0% of the change)."
    );
});

test("empty rows omit a largest contributor sentence", () => {
    const data = {
        kind: "amount",
        total: {
            value0: 1,
            value1: 2,
            delta: 1,
            delta_ratio: 1,
            volume: 1,
            price: 0,
        },
        rows: [],
    };
    expect(buildHeadline(data, "Spend")).toBe(
        "Spend rose by 1.00 (+100.0%), from 1.00 to 2.00. Volume effect +1.00, price effect +0.00."
    );
});

test("negative share is signed when the contributor moves against the total", () => {
    const data = {
        kind: "amount",
        total: {
            value0: 200,
            value1: 100,
            delta: -100,
            delta_ratio: -0.5,
            volume: -100,
            price: 0,
        },
        rows: [
            {
                label: "Countertrend Supplier",
                status: "continuing",
                delta: 300,
                share: -3,
            },
        ],
    };
    expect(buildHeadline(data, "Spend")).toBe(
        "Spend fell by 100.00 (-50.0%), from 200.00 to 100.00. Volume effect -100.00, price effect +0.00. Largest contributor: Countertrend Supplier (+300.00, -300.0% of the change)."
    );
});
