import { render, screen, within } from "@testing-library/react";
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
    expect(screen.getByText(/1,240 typical error/)).toBeInTheDocument();
    expect(screen.getByTestId("delta")).toHaveTextContent("+200");
    expect(screen.getByTestId("delta")).toHaveTextContent("(+4%)");
    expect(screen.getByText("Estimates from a model trained on your data — not guarantees")).toBeInTheDocument();
  });

  it("warns when an input is near the edge of what the data covers", () => {
    panel(model, { ...regression, warnings: [{ driver: "unit_price", kind: "near_edge" }] });
    const list = screen.getByRole("list", { name: "Warnings" });
    expect(within(list).getByText(/unit_price is outside the range most of your data covers/)).toBeInTheDocument();
  });

  it("shows the weak-model danger banner and the fallback info banner", () => {
    panel({ ...model, weak_model: true, warning: "Prediction didn't produce a model — showing KPI-based what-if instead" }, regression);
    expect(screen.getByRole("alert")).toHaveTextContent("This model barely beats a simple guess — don't rely on it");
    expect(screen.getByRole("status")).toHaveTextContent("showing KPI-based what-if instead");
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

  it("invites the user to move a slider when no KPI is affected yet", () => {
    panel({ mode: "formula", drivers: [], baseline_inputs: {} }, { output: { kpis: [] }, baseline_output: { kpis: [] }, delta: {}, warnings: [] });
    expect(screen.getByText("Move a slider to see how your KPIs would change.")).toBeInTheDocument();
  });
});
