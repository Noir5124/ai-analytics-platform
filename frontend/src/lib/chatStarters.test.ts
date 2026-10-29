import { describe, expect, it } from "vitest";
import { chatStarters } from "./chatStarters";

const kpi = (id: string, direction: string, delta_pct?: number) => ({
  id, label: id.toUpperCase().slice(0, 1) + id.slice(1), description: "", unit: "none", direction, formula: "", status: "ok", value: 1, delta_pct, delta: delta_pct,
});

const pred = { target: "revenue", leaderboard: [{ model: "linear" }], best_model: "linear" };

describe("chatStarters", () => {
  it("falls back to data quality when nothing else exists", () => {
    expect(chatStarters({})).toEqual(["What are the main data quality issues?"]);
    expect(chatStarters(undefined)).toEqual(["What are the main data quality issues?"]);
  });

  it("asks about the KPI with the largest worsening change", () => {
    const results = { kpis: { kpis: [kpi("sales", "higher_is_better", -5), kpi("cost", "lower_is_better", 12), kpi("late", "lower_is_better", -30), kpi("mix", "neutral", -90), kpi("rev", "higher_is_better", 40)] } };
    expect(chatStarters(results)).toEqual(["Why is Cost getting worse?"]);
  });

  it("skips KPIs that only improved or have no delta", () => {
    const results = { kpis: { kpis: [kpi("sales", "higher_is_better", 5), kpi("cost", "lower_is_better", undefined)] } };
    expect(chatStarters(results)).toEqual(["What are the main data quality issues?"]);
  });

  it("asks what drives the prediction target", () => {
    expect(chatStarters({ prediction: pred })).toEqual(["What drives revenue?"]);
  });

  it("asks how to improve the what-if target", () => {
    const results = { prediction: pred, whatif: { status: "ok", mode: "model", target: "revenue", drivers: [{ name: "price", kind: "numeric", min: 0, max: 1, step: 1, baseline: 0 }], baseline_inputs: {} } };
    expect(chatStarters(results)).toEqual(["What drives revenue?", "How could we improve revenue?"]);
  });

  it("returns at most three, in order", () => {
    const results = {
      kpis: { kpis: [kpi("cost", "lower_is_better", 12)] },
      prediction: pred,
      whatif: { status: "ok", mode: "model", target: "revenue", drivers: [{ name: "price", kind: "numeric", min: 0, max: 1, step: 1, baseline: 0 }], baseline_inputs: {} },
    };
    expect(chatStarters(results)).toEqual(["Why is Cost getting worse?", "What drives revenue?", "How could we improve revenue?"]);
  });
});
