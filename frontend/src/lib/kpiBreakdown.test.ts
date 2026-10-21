import { describe, expect, it } from "vitest";
import { breakdownKind, breakdownSpec, isAdditive } from "./kpiBreakdown";
import type { Kpi } from "./kpis";

const items = (n: number) => Array.from({ length: n }, (_, i) => ({ label: `G${i}`, value: n - i }));
const kpi = (formula: string, n: number, over: Partial<Kpi> = {}): Kpi => ({
  id: "k", label: "Measure", description: "d", unit: "count", direction: "neutral", formula, status: "ok", value: 10,
  group: { by: "category", items: items(n) }, ...over,
});

describe("isAdditive", () => {
  it.each([
    ["sum(revenue)", true],
    ["sum(revenue) - sum(cost)", true],
    ["mean(lead_time)", false],
    ["share(late_flag) * 100", false],
    ["sum(revenue) / count_distinct(order_id)", false],
    ["(sum(revenue) - sum(cost)) / sum(revenue) * 100", false],
  ])("%s -> %s", (f, expected) => expect(isAdditive(f)).toBe(expected));
});

describe("breakdownKind", () => {
  it("uses a donut for additive totals with up to 6 groups", () => {
    expect(breakdownKind(kpi("sum(revenue)", 6))).toBe("donut");
    expect(breakdownKind(kpi("sum(revenue)", 2))).toBe("donut");
  });
  it("uses ranked bars for additive totals with more than 6 groups", () => {
    expect(breakdownKind(kpi("sum(revenue)", 7))).toBe("bars");
  });
  it("uses ranked bars when an additive total has negative groups (no share of total)", () => {
    const k = kpi("sum(revenue) - sum(cost)", 3);
    k.group = { by: "category", items: [{ label: "A", value: 5 }, { label: "B", value: -2 }] };
    expect(breakdownKind(k)).toBe("bars");
  });
  it("uses a lollipop for averages and rates at any group count", () => {
    expect(breakdownKind(kpi("mean(lead_time)", 3))).toBe("lollipop");
    expect(breakdownKind(kpi("share(late_flag) * 100", 12, { unit: "percent" }))).toBe("lollipop");
  });
});

describe("breakdownSpec", () => {
  it("builds a donut with the centre total", () => {
    const s = breakdownSpec(kpi("sum(revenue)", 3, { label: "Total revenue" }));
    expect(s).toMatchObject({ type: "donut", centerTotal: true, title: "Total revenue by category", accent: "money" });
    expect(s?.insight).toBe("G0 brings 50% of total revenue");
  });
  it("builds gradient bars with an average reference line", () => {
    const s = breakdownSpec(kpi("sum(revenue)", 8));
    expect(s).toMatchObject({ type: "hbar", gradient: true });
    expect(s?.reference?.value).toBeCloseTo(4.5);
  });
  it("builds a lollipop referenced to the overall KPI value", () => {
    const s = breakdownSpec(kpi("mean(lead_time)", 3, { value: 2, label: "Avg lead time" }));
    expect(s).toMatchObject({ type: "lollipop", reference: { value: 2, label: "Overall" }, accent: "operations" });
    expect(s?.insight).toBe("G0 has the highest avg lead time (3), 50% above the overall value");
  });
  it("is null for fewer than two groups or no group", () => {
    expect(breakdownSpec(kpi("sum(revenue)", 1))).toBeNull();
    expect(breakdownSpec({ ...kpi("sum(revenue)", 2), group: undefined })).toBeNull();
  });
});
