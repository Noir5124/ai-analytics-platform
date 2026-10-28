import { describe, expect, it } from "vitest";
import { buildGoal, changeText, estimateText, goalText, guidedQuestions, noSuggestionText } from "./guided";
import type { CounterfactualResult, WhatIfConfig } from "./whatif";

const config = (over: Partial<WhatIfConfig> = {}): WhatIfConfig => ({
  mode: "model", target: "shipping_cost", task: "regression",
  drivers: [
    { name: "distance", kind: "numeric", min: 10, max: 110, step: 1, p5: 20, p95: 100, baseline: 100 },
    { name: "carrier", kind: "categorical", categories: ["DHL", "UPS", "FedEx", "TNT", "USPS", "Other"], baseline: "DHL" },
    { name: "weight", kind: "numeric", min: 1, max: 50, step: 1, p5: 2, p95: 40, baseline: 0 },
    { name: "fourth", kind: "numeric", min: 0, max: 10, step: 1, baseline: 5 },
  ],
  baseline_inputs: { distance: 100, carrier: "DHL", weight: 0, fourth: 5 },
  ...over,
});

describe("guidedQuestions", () => {
  it("offers +-10% and +-25% on numbers, clamped to the range the data covers", () => {
    const [distance] = guidedQuestions(config());
    expect(distance.prompt).toBe("What if distance changes by…");
    // +25% (125) and +10% (110 is the maximum, so it stays; 125 clamps to the same value and is dropped)
    expect(distance.presets.map((p) => [p.label, p.value])).toEqual([["−25%", 75], ["−10%", 90], ["+10%", 110]]);
    expect(distance.presets.every((p) => (p.value as number) >= 10 && (p.value as number) <= 110)).toBe(true);
  });

  it("labels a preset by the change it actually makes after clamping", () => {
    const wide = config({ drivers: [{ name: "distance", kind: "numeric", min: 10, max: 105, step: 1, baseline: 100 }] });
    const [q] = guidedQuestions(wide);
    expect(q.presets.map((p) => [p.label, p.value])).toEqual([["−25%", 75], ["−10%", 90], ["+5%", 105]]);
  });

  it("offers each other category, up to four", () => {
    const carrier = guidedQuestions(config())[1];
    expect(carrier.prompt).toBe("What if carrier is…");
    expect(carrier.presets.map((p) => p.value)).toEqual(["UPS", "FedEx", "TNT", "USPS"]);
    expect(carrier.presets[0].description).toBe("carrier: DHL → UPS");
  });

  it("skips a number whose usual value is zero, and covers only the first three drivers", () => {
    const names = guidedQuestions(config()).map((q) => q.driver.name);
    expect(names).toEqual(["distance", "carrier"]);
  });

  it("moves percent drivers (KPI mode) by points, within their bounds", () => {
    const formula = config({
      mode: "formula",
      drivers: [{ name: "revenue", kind: "percent", min: -50, max: 50, step: 5, baseline: 0, large_change: 45 }],
      baseline_inputs: { revenue: 0 },
    });
    expect(guidedQuestions(formula)[0].presets.map((p) => [p.label, p.value])).toEqual([["−25%", -25], ["−10%", -10], ["+10%", 10], ["+25%", 25]]);
  });
});

describe("goals and suggestion wording", () => {
  it("builds a class goal or a signed percentage goal, and rejects an invalid form", () => {
    expect(buildGoal("classification", { targetClass: "on_time", direction: "up", pct: 10 })).toEqual({ target_class: "on_time" });
    expect(buildGoal("classification", { targetClass: "", direction: "up", pct: 10 })).toBeNull();
    expect(buildGoal("regression", { targetClass: "", direction: "down", pct: 15 })).toEqual({ change_pct: -15 });
    expect(buildGoal("regression", { targetClass: "", direction: "up", pct: 0 })).toBeNull();
    expect(buildGoal("regression", { targetClass: "", direction: "up", pct: 5000 })).toBeNull();
    expect(buildGoal("regression", { targetClass: "", direction: "up", pct: Number.NaN })).toBeNull();
  });

  it("describes goals", () => {
    expect(goalText({ target_class: "on_time" }, "late_delivery")).toBe("late_delivery = on_time");
    expect(goalText({ change_pct: -10, target_value: 225 }, "shipping_cost")).toBe("shipping_cost down 10% (about 225)");
  });

  it("describes a change with its relative size", () => {
    expect(changeText(config(), { driver: "distance", from: 100, to: 80 })).toBe("distance: 100 → 80 (−20%)");
    expect(changeText(config(), { driver: "carrier", from: "DHL", to: "UPS" })).toBe("carrier: DHL → UPS");
  });

  it("describes an estimate with its range or likely outcomes", () => {
    expect(estimateText(config(), { change_pct: 10 }, { value: 210, range: { low: 150, high: 270, level: 0.9 } })).toBe(
      "Estimated shipping_cost: 210 · 90% range 150 to 270",
    );
    expect(estimateText(config({ range_coverage: 0.86 }), { change_pct: 10 }, { value: 210, range: { low: 150, high: 270, level: 0.9 } })).toBe(
      "Estimated shipping_cost: 210 · range 150 to 270 (held for 86% of unseen rows)",
    );
    const cls = config({ task: "classification", target: "late_delivery" });
    expect(
      estimateText(cls, { target_class: "on_time" }, { predicted_class: "on_time", probabilities: { on_time: 0.62, late: 0.38 }, likely_set: ["on_time", "late"] }),
    ).toBe("Most likely: on_time · chance of on_time: 62% · likely outcomes: on_time, late");
  });

  it("explains an empty result", () => {
    const empty = { already_achieved: true, suggestions: [] } as unknown as CounterfactualResult;
    expect(noSuggestionText(empty)).toContain("already there");
    expect(noSuggestionText({ ...empty, already_achieved: false })).toContain("No change within the range your data covers");
  });
});
