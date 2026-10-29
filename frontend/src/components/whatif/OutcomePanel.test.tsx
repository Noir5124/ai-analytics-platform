import { cleanup, render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { SimulateResult, WhatIfConfig } from "../../lib/whatif";
import { OutcomePanel } from "./OutcomePanel";

const model: WhatIfConfig = { mode: "model", drivers: [], baseline_inputs: {}, target: "revenue", task: "regression", error_band: 1240 };
const regression: SimulateResult = { output: { value: 5200, error_band: 1240 }, baseline_output: { value: 5000 }, delta: 200, warnings: [] };

const panel = (config: WhatIfConfig, result: SimulateResult | undefined, over: Partial<Parameters<typeof OutcomePanel>[0]> = {}) =>
  render(<OutcomePanel config={config} result={result} loading={false} error={null} directions={{}} {...over} />);

describe("OutcomePanel", () => {
  it("shows the estimate, its typical error, the change and the disclaimer", () => {
    panel(model, regression);
    expect(screen.getByTestId("outcome-value")).toHaveTextContent("5,200");
    expect(screen.getByText("± 1,240 typical error (RMSE)")).toBeInTheDocument();
    expect(screen.getByTestId("delta")).toHaveTextContent("+200");
    expect(screen.getByTestId("delta")).toHaveTextContent("(+4%)");
    expect(screen.getByText("Estimates from a model trained on your data — not guarantees")).toBeInTheDocument();
  });

  it("labels the error band MAE when the model reports it", () => {
    panel({ ...model, error_metric: "mae" }, regression);
    expect(screen.getByText("± 1,240 typical error (MAE)")).toBeInTheDocument();
  });

  it("shows the same too-good-to-be-true warning as the Predictions tab", () => {
    panel({ ...model, suspiciously_good: true, leakage_warning: { features: ["delivery_time"], reason: "Almost perfectly accurate." } }, regression);
    expect(screen.getByTestId("outcome-note")).toHaveTextContent(/Results look too good to be true — delivery_time may leak the answer.*Almost perfectly accurate\./);
  });

  it("puts a full stop between the leakage warning and the reason", () => {
    panel({ ...model, suspiciously_good: true, leakage_warning: { features: ["delivery_time"], reason: "This model is almost perfectly accurate" } }, regression);
    expect(screen.getByTestId("outcome-note")).toHaveTextContent("delivery_time may leak the answer. This model is almost perfectly accurate.");
  });

  it("does not warn about leakage for a normal model", () => {
    panel(model, regression);
    expect(screen.queryByText(/too good to be true/)).not.toBeInTheDocument();
  });

  it("warns when an input is near the edge of what the data covers", () => {
    panel(model, { ...regression, warnings: [{ driver: "unit_price", kind: "near_edge" }] });
    expect(screen.getByTestId("outcome-note")).toHaveTextContent(/unit_price is outside the range most of your data covers/);
  });

  it("merges every caution into one note line, each said once", () => {
    panel(
      {
        ...model, weak_model: true, suspiciously_good: true, leakage_warning: { features: ["delivery_time"], reason: "Almost perfectly accurate." },
        warning: "Prediction didn't produce a model — showing KPI-based what-if instead",
        model_note: "What-if uses the linear model because the deep-learning model needs the GPU backend",
      },
      { ...regression, warnings: [{ driver: "unit_price", kind: "near_edge" }, { driver: "unit_price", kind: "near_edge" }] },
    );
    expect(screen.getAllByTestId("outcome-note")).toHaveLength(1);
    expect(screen.getAllByRole("alert")).toHaveLength(1); // the weak / leakage part only, inside the same line
    expect(screen.getByRole("alert")).toHaveClass("text-danger");
    expect(screen.getByRole("alert")).toHaveTextContent(/barely beats a simple guess.*too good to be true/);
    expect(screen.getByTestId("outcome-note")).toContainElement(screen.getByRole("alert"));
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    const note = screen.getByTestId("outcome-note");
    for (const part of [/barely beats a simple guess/, /too good to be true/, /showing KPI-based what-if instead/, /deep-learning model needs the GPU backend/]) {
      expect(note.textContent?.match(new RegExp(part, "g"))).toHaveLength(1);
    }
    expect(note.textContent?.match(/outside the range most of your data covers/g)).toHaveLength(1);
  });

  it("keeps a warning tone for the leakage caution when the model is not weak", () => {
    panel({ ...model, suspiciously_good: true, leakage_warning: { features: ["x"], reason: "Too accurate." } }, regression);
    expect(screen.getByRole("alert")).toHaveClass("text-warning");
  });

  it("shows no note line when there is nothing to say", () => {
    panel(model, regression);
    expect(screen.queryByTestId("outcome-note")).not.toBeInTheDocument();
  });

  it("shows the backend's message instead of a result when inputs are rejected", () => {
    panel(model, undefined, { error: "unit_price must be between 10 and 110." });
    expect(screen.getByRole("alert")).toHaveTextContent("unit_price must be between 10 and 110.");
  });

  it("shows class probabilities for a classification target", () => {
    const config: WhatIfConfig = { ...model, task: "classification", target: "late_delivery", error_band: null };
    panel(config, {
      output: { probabilities: { No: 0.3, Yes: 0.7 }, predicted_class: "Yes" },
      baseline_output: { probabilities: { No: 0.5, Yes: 0.5 }, predicted_class: "No" },
      delta: { No: -0.2, Yes: 0.2 },
      warnings: [],
    });
    expect(screen.getByTestId("outcome-value")).toHaveTextContent("Yes");
    const list = screen.getByRole("list", { name: "Chance of each outcome" });
    const items = within(list).getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("Yes70%+20 pts");
    expect(items[1]).toHaveTextContent("No30%−20 pts");
  });

  it("colours KPI changes by whether the direction is good or bad (formula mode)", () => {
    const config: WhatIfConfig = { mode: "formula", drivers: [], baseline_inputs: {} };
    panel(
      config,
      {
        output: {
          kpis: [
            { id: "revenue", label: "Revenue", value: 1100, unit: "currency", baseline_value: 1000, delta: 100 },
            { id: "cost_ratio", label: "Cost ratio", value: 60, unit: "percent", baseline_value: 50, delta: 10 },
          ],
        },
        baseline_output: { kpis: [] },
        delta: { revenue: 100, cost_ratio: 10 },
        warnings: [],
      },
      { directions: { revenue: "higher_is_better", cost_ratio: "lower_is_better" } },
    );
    const tones = screen.getAllByTestId("delta").map((d) => d.getAttribute("data-tone"));
    expect(tones).toEqual(["good", "bad"]);
  });

  it("words formula mode as a mechanical recomputation, with percentage KPIs changing in points", () => {
    const config: WhatIfConfig = { mode: "formula", drivers: [], baseline_inputs: {} };
    panel(config, {
      output: { kpis: [{ id: "margin", label: "Margin", value: 41.2, unit: "percent", baseline_value: 40, delta: 1.2 }] },
      baseline_output: { kpis: [] },
      delta: { margin: 1.2 },
      warnings: [{ driver: "cost", kind: "large_change" }],
    });
    expect(screen.getByText("Recomputed from your KPI formulas — a mechanical what-if, not a prediction")).toBeInTheDocument();
    expect(screen.queryByText(/trained on your data/)).not.toBeInTheDocument();
    expect(screen.getByTestId("delta")).toHaveTextContent("+1.2 pts");
    expect(screen.getByTestId("delta")).not.toHaveTextContent("%)");
    expect(screen.getByText(/cost is a large change/)).toBeInTheDocument();
    expect(screen.queryByText(/range most of your data covers/)).not.toBeInTheDocument();
  });

  it("invites the user to move a slider when no KPI is affected yet", () => {
    panel({ mode: "formula", drivers: [], baseline_inputs: {} }, { output: { kpis: [] }, baseline_output: { kpis: [] }, delta: {}, warnings: [] });
    expect(screen.getByText("Move a slider to see how your KPIs would change.")).toBeInTheDocument();
  });
});

describe("OutcomePanel ranges", () => {
  const ranged: SimulateResult = { ...regression, output: { value: 5200, range: { low: 4100, high: 6300, level: 0.9 } } };

  it("shows the 90% range for a number target, with the time assumption only when asked", () => {
    const { unmount } = panel(model, ranged);
    expect(screen.getByTestId("outcome-range")).toHaveTextContent("Aims for 9 in 10 times between 4,100 and 6,300");
    unmount();
    const measured = panel({ ...model, range_coverage: 0.85 }, ranged);
    expect(screen.getByTestId("outcome-range")).toHaveTextContent("Between 4,100 and 6,300 (the real value fell inside such a range for 85% of unseen rows)");
    measured.unmount();
    panel(model, ranged);
    expect(screen.queryByTestId("time-assumption")).not.toBeInTheDocument();
    unmount();
    panel(model, ranged, { timeValidated: true });
    expect(screen.getByTestId("time-assumption")).toHaveTextContent("Assumes future data behaves like the past");
  });

  it("shows no range line, and no assumption, when the model has no range", () => {
    panel(model, regression, { timeValidated: true });
    expect(screen.queryByTestId("outcome-range")).not.toBeInTheDocument();
    expect(screen.queryByTestId("time-assumption")).not.toBeInTheDocument();
  });

  it("shows the likely set for a class target", () => {
    const cls: WhatIfConfig = { ...model, task: "classification", target: "late" };
    const result: SimulateResult = {
      output: { predicted_class: "yes", probabilities: { yes: 0.55, no: 0.45 }, likely_set: ["yes", "no"] },
      baseline_output: { predicted_class: "no", probabilities: { yes: 0.4, no: 0.6 } }, delta: { yes: 0.15, no: -0.15 }, warnings: [],
    };
    panel(cls, result, { timeValidated: true });
    expect(screen.getByTestId("likely-set")).toHaveTextContent("Likely outcomes (aims for 9 in 10 times): yes, no");
    expect(screen.getByTestId("time-assumption")).toBeInTheDocument();
    cleanup();
    panel({ ...cls, range_coverage: 0.88 }, result);
    expect(screen.getByTestId("likely-set")).toHaveTextContent("Likely outcomes (held the right one for 88% of unseen rows): yes, no");
  });
});
