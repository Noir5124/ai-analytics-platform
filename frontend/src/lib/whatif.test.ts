import { describe, expect, it } from "vitest";
import { compareColumns, compareRows, getWhatIf, MAX_COMPARE, typicalRange } from "./whatif";
import type { Scenario, WhatIfConfig } from "./whatif";

const formula: WhatIfConfig = {
  mode: "formula",
  drivers: [{ name: "revenue", kind: "percent", min: -50, max: 50, step: 5, p5: -45, p95: 45, baseline: 0 }],
  baseline_inputs: { revenue: 0 },
};

const scenario = (n: number, kpis: { id: string; label: string; value: number; baseline: number }[]): Scenario => ({
  id: `s${n}`, name: `S${n}`, inputs: { revenue: n * 10 }, created_at: "",
  outputs: {
    output: { kpis: kpis.map((k) => ({ id: k.id, label: k.label, value: k.value, unit: "currency", baseline_value: k.baseline, delta: k.value - k.baseline })) },
    baseline_output: { kpis: kpis.map((k) => ({ id: k.id, label: k.label, value: k.baseline, unit: "currency" })) },
    delta: {},
  },
});

describe("whatif helpers", () => {
  it("places the typical range as a share of the track", () => {
    expect(typicalRange({ name: "x", kind: "numeric", min: 0, max: 200, step: 1, p5: 50, p95: 150, baseline: 100 })).toEqual({ left: 25, width: 50 });
  });

  it("ignores a what-if payload without drivers", () => {
    expect(getWhatIf({ whatif: { mode: "model", drivers: [] } })).toBeNull();
    expect(getWhatIf({})).toBeNull();
  });

  it("compares formula scenarios against the baseline KPI values, keeping unaffected KPIs at baseline", () => {
    const a = scenario(1, [{ id: "rev", label: "Revenue", value: 1100, baseline: 1000 }]);
    const b = scenario(2, [{ id: "rev", label: "Revenue", value: 1200, baseline: 1000 }, { id: "profit", label: "Profit", value: 330, baseline: 300 }]);
    const cols = compareColumns(formula, undefined, [a, b]);
    expect(cols.map((c) => c.title)).toEqual(["Baseline", "S1", "S2"]);
    const rows = compareRows(formula, cols);
    expect(rows.find((r) => r.label === "revenue")?.cells).toEqual(["0%", "+10%", "+20%"]);
    expect(rows.find((r) => r.label === "Revenue")?.cells).toEqual(["1,000.00", "1,100.00", "1,200.00"]);
    expect(rows.find((r) => r.label === "Profit")?.cells).toEqual(["300.00", "300.00", "330.00"]);
  });

  it("never lists more than four scenarios", () => {
    const many = [1, 2, 3, 4, 5, 6].map((n) => scenario(n, []));
    expect(compareColumns(formula, undefined, many)).toHaveLength(MAX_COMPARE + 1); // baseline + four
  });
});
