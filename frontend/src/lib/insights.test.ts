import { describe, expect, it } from "vitest";
import type { ChartSpec } from "./charts";
import { insightFor, pctText, shareInsight, topVsReferenceInsight, trendInsight } from "./insights";

describe("pctText", () => {
  it("rounds sensibly", () => {
    expect(pctText(48.2)).toBe("48%");
    expect(pctText(4.04)).toBe("4%");
    expect(pctText(4.26)).toBe("4.3%");
    expect(pctText(-12.4)).toBe("12%");
  });
  it("never rounds a share up to 100% or down to 0% when it is not exactly that", () => {
    expect(pctText(99.6)).toBe("99.6%");
    expect(pctText(99.96)).toBe("99.9%");
    expect(pctText(99.04)).toBe("99%");
    expect(pctText(99)).toBe("99%");
    expect(pctText(100)).toBe("100%");
    expect(pctText(0)).toBe("0%");
    expect(pctText(0.03)).toBe("<0.1%");
    expect(pctText(0.4)).toBe("0.4%");
  });
});

describe("shareInsight", () => {
  const items = [{ label: "Electronics", value: 48 }, { label: "Toys", value: 32 }, { label: "Other", value: 20 }];
  it("names the largest named group's share", () => {
    expect(shareInsight(items, "Total revenue")).toBe("Electronics brings 48% of total revenue");
  });
  it("ignores a pooled Other as the top group", () => {
    expect(shareInsight([{ label: "A", value: 1 }, { label: "Other", value: 9 }], "Revenue")).toBe("A brings 10% of revenue");
  });
  it("says nothing for insufficient or negative data", () => {
    expect(shareInsight([{ label: "A", value: 5 }], "x")).toBeNull();
    expect(shareInsight([{ label: "A", value: 5 }, { label: "B", value: -1 }], "x")).toBeNull();
    expect(shareInsight([{ label: "A", value: 0 }, { label: "B", value: 0 }], "x")).toBeNull();
  });
});

describe("topVsReferenceInsight", () => {
  const items = [{ label: "SUP-010", value: 7.84 }, { label: "SUP-002", value: 7.2 }];
  it("compares the top group with the reference", () => {
    expect(topVsReferenceInsight(items, "Avg lead time", "none", 7.54, "the overall value")).toBe(
      "SUP-010 has the highest avg lead time (7.84), 4% above the overall value",
    );
  });
  it("uses points for percent units", () => {
    expect(topVsReferenceInsight([{ label: "A", value: 12 }, { label: "B", value: 8 }], "Late rate", "percent", 9, "the overall value")).toBe(
      "A has the highest late rate (12.0%), 3 pts above the overall value",
    );
  });
  it("drops the comparison when the top is not above the reference or the reference is not positive", () => {
    expect(topVsReferenceInsight(items, "Avg", "none", 9, "x")).toBe("SUP-010 has the highest avg (7.84)");
    expect(topVsReferenceInsight(items, "Avg", "none", 0, "x")).toBe("SUP-010 has the highest avg (7.84)");
  });
  it("is null with fewer than two groups", () => {
    expect(topVsReferenceInsight([items[0]], "Avg", "none", 1, "x")).toBeNull();
  });
});

describe("trendInsight", () => {
  it("describes first-to-last change", () => {
    expect(trendInsight([100, 90, 112], "currency")).toBe("Up 12% from first to last period");
    expect(trendInsight([100, 50], "count")).toBe("Down 50% from first to last period");
    expect(trendInsight([10, 10], "count")).toBe("Flat from first to last period");
  });
  it("uses points for percent units", () => {
    expect(trendInsight([10, 12.3], "percent")).toBe("Up 2.3 pts from first to last period");
  });
  it("says nothing for a single point or a zero start", () => {
    expect(trendInsight([5], "count")).toBeNull();
    expect(trendInsight([0, 5], "count")).toBeNull();
    expect(trendInsight([1, Number.NaN], "count")).toBeNull();
  });
});

describe("insightFor", () => {
  const spec = (over: Partial<ChartSpec>): ChartSpec => ({ id: "c", type: "hbar", title: "t", series: [{ key: "value", label: "Revenue" }], data: [], ...over });
  it("summarises bar charts from their own data", () => {
    const s = spec({ data: [{ label: "A", value: 30 }, { label: "B", value: 10 }], unit: "count" });
    expect(insightFor(s)).toBe("A has the highest revenue (30), 50% above the average");
  });
  it("excludes the partial last period from trends", () => {
    const s = spec({
      type: "line",
      x: "period",
      unit: "count",
      data: [{ period: "a", value: 100 }, { period: "b", value: 120 }, { period: "c", value: 5 }],
      annotations: [{ type: "partial_last_period", label: "c" }],
    });
    expect(insightFor(s)).toBe("Up 20% from first to last period");
  });
  it("says nothing for multi-series, other types, or too little data", () => {
    expect(insightFor(spec({ series: [{ key: "a", label: "A" }, { key: "b", label: "B" }] }))).toBeNull();
    expect(insightFor(spec({ type: "scatter" }))).toBeNull();
    expect(insightFor(spec({ data: [{ label: "A", value: 1 }] }))).toBeNull();
  });
  it("words donut takeaways as shares of the total", () => {
    expect(insightFor(spec({ type: "donut", data: [{ label: "A", value: 3 }, { label: "B", value: 1 }] }))).toBe("A makes up 75% of the total");
  });
});
