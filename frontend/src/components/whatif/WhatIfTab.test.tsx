import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Scenario, SimulateResult } from "../../lib/whatif";
import { WhatIfTab } from "./WhatIfTab";

const api = vi.hoisted(() => ({
  simulate: vi.fn(),
  listScenarios: vi.fn(),
  createScenario: vi.fn(),
  deleteScenario: vi.fn(),
  counterfactual: vi.fn(),
}));
vi.mock("../../lib/whatif", async (orig) => ({ ...(await orig<typeof import("../../lib/whatif")>()), ...api }));

const modelResults = {
  whatif: {
    mode: "model", target: "revenue", task: "regression", error_band: 100, baseline_output: null,
    drivers: [
      { name: "unit_price", kind: "numeric", min: 10, max: 110, step: 5, p5: 20, p95: 60, baseline: 40 },
      { name: "region", kind: "categorical", categories: ["North", "South"], baseline: "South" },
    ],
    baseline_inputs: { unit_price: 40, region: "South" },
  },
};

const formulaResults = {
  whatif: {
    mode: "formula", baseline_output: null,
    drivers: [{ name: "revenue", kind: "percent", min: -50, max: 50, step: 5, large_change: 45, baseline: 0, role: "revenue", kpis: ["total_revenue"] }],
    baseline_inputs: { revenue: 0 },
  },
  kpis: { kpis: [{ id: "total_revenue", label: "Total revenue", description: "", unit: "currency", direction: "higher_is_better", formula: "sum(revenue)", status: "ok", value: 1000 }] },
};

const sim = (value: number, warnings: SimulateResult["warnings"] = []): SimulateResult => ({
  output: { value, error_band: 100 }, baseline_output: { value: 5000 }, delta: value - 5000, warnings,
});

const scenario = (n: number): Scenario => ({
  id: `s${n}`, name: `Scenario ${n}`, inputs: { unit_price: 40 + n * 5 }, created_at: "2025-01-01",
  outputs: { output: { value: 5000 + n * 100 }, baseline_output: { value: 5000 }, delta: n * 100 },
});

function renderTab(results: Record<string, unknown>) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
  return render(
    <QueryClientProvider client={client}>
      <WhatIfTab runId="r1" results={results} />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  Object.values(api).forEach((m) => m.mockReset());
  api.simulate.mockImplementation(async (_id: string, inputs: Record<string, number>) => sim(inputs.unit_price ? 5000 + (inputs.unit_price - 40) * 10 : 5000));
  api.listScenarios.mockResolvedValue([]);
});

describe("WhatIfTab outcome panel layout", () => {
  it("keeps the outcome card sticky below the top bar", async () => {
    renderTab(modelResults);
    const value = await screen.findByTestId("outcome-value");
    const panel = value.closest(".card");
    expect(panel?.className).toContain("lg:sticky");
    expect(panel?.className).toContain("lg:top-[4.5rem]");
  });
});

describe("WhatIfTab model mode", () => {
  it("asks for the baseline first, then re-scores after the 250 ms pause when a slider moves", async () => {
    renderTab(modelResults);
    await waitFor(() => expect(screen.getByTestId("outcome-value")).toHaveTextContent("5,000"));
    expect(api.simulate).toHaveBeenCalledWith("r1", {});
    fireEvent.change(screen.getByRole("slider", { name: "unit_price" }), { target: { value: "60" } });
    fireEvent.change(screen.getByRole("slider", { name: "unit_price" }), { target: { value: "70" } });
    expect(api.simulate).toHaveBeenCalledTimes(1); // nothing sent while the slider is still moving
    await waitFor(() => expect(screen.getByTestId("outcome-value")).toHaveTextContent("5,300"));
    expect(api.simulate).toHaveBeenCalledTimes(2);
    expect(api.simulate).toHaveBeenLastCalledWith("r1", { unit_price: 70 });
  });

  it("returns to the baseline with Reset", async () => {
    renderTab(modelResults);
    await screen.findByTestId("outcome-value");
    const reset = screen.getByRole("button", { name: /Reset to baseline/ });
    expect(reset).toBeDisabled();
    fireEvent.change(screen.getByRole("slider"), { target: { value: "60" } });
    expect(reset).toBeEnabled();
    fireEvent.click(reset);
    expect(screen.getByTestId("value-unit_price")).toHaveTextContent("40");
  });

  it("shows the near-edge warning from the simulator", async () => {
    api.simulate.mockResolvedValue(sim(5600, [{ driver: "unit_price", kind: "near_edge" }]));
    renderTab(modelResults);
    expect(await screen.findByText(/unit_price is outside the range most of your data covers/)).toBeInTheDocument();
  });

  it("carries the Predictions tab's leakage warning over to the what-if", async () => {
    const leaky = { whatif: { ...modelResults.whatif, suspiciously_good: true, leakage_warning: { features: ["unit_price"], reason: "Do not rely on it." } } };
    renderTab(leaky);
    expect(await screen.findByText(/Results look too good to be true — unit_price may leak the answer/)).toBeInTheDocument();
  });

  it("says so when the inputs are just the first columns because the model found no drivers", async () => {
    renderTab({ whatif: { ...modelResults.whatif, drivers_from_importance: false } });
    expect(await screen.findByText("The model found no clear drivers — these inputs are shown in column order")).toBeInTheDocument();
  });

  it("omits that note when drivers came from importance", async () => {
    renderTab({ whatif: { ...modelResults.whatif, drivers_from_importance: true } });
    await screen.findByTestId("outcome-value");
    expect(screen.queryByText(/found no clear drivers/)).not.toBeInTheDocument();
  });

  it("shows a rejected request's message inline", async () => {
    const { ApiError } = await import("../../lib/api");
    api.simulate.mockRejectedValue(new ApiError(400, "out_of_range", "unit_price must be between 10 and 110."));
    renderTab(modelResults);
    expect(await screen.findByText("unit_price must be between 10 and 110.")).toBeInTheDocument();
  });

  it("saves a scenario with only the inputs that changed, and lists it", async () => {
    api.createScenario.mockResolvedValue(scenario(1));
    renderTab(modelResults);
    await screen.findByTestId("outcome-value");
    const save = screen.getByRole("button", { name: "Save scenario" });
    fireEvent.change(screen.getByLabelText("Scenario name"), { target: { value: "Higher price" } });
    expect(save).toBeDisabled(); // nothing changed yet
    fireEvent.change(screen.getByRole("slider"), { target: { value: "60" } });
    expect(save).toBeEnabled();
    api.listScenarios.mockResolvedValue([{ ...scenario(1), name: "Higher price" }]);
    fireEvent.click(save);
    await waitFor(() => expect(api.createScenario).toHaveBeenCalledWith("r1", "Higher price", { unit_price: 60 }));
    const list = await screen.findByRole("list", { name: "Saved scenarios" });
    expect(within(list).getByText("Higher price")).toBeInTheDocument();
  });

  it("compares at most four scenarios side by side with the baseline", async () => {
    api.listScenarios.mockResolvedValue([1, 2, 3, 4, 5].map(scenario));
    renderTab(modelResults);
    const list = await screen.findByRole("list", { name: "Saved scenarios" });
    const boxes = within(list).getAllByRole("checkbox");
    boxes.slice(0, 4).forEach((b) => fireEvent.click(b));
    expect(boxes[4]).toBeDisabled();
    const table = await screen.findByRole("table");
    expect(within(table).getAllByRole("columnheader").map((h) => h.textContent)).toEqual([" ", "Baseline", "Scenario 1", "Scenario 2", "Scenario 3", "Scenario 4"]);
    const price = within(table).getByRole("row", { name: /unit_price/ });
    expect(price).toHaveTextContent("4045505560");
    expect(within(table).getByRole("row", { name: /Estimated revenue/ })).toHaveTextContent("5,000");
    fireEvent.click(boxes[0]);
    expect(boxes[4]).toBeEnabled();
  });

  it("explains when the simulator is unavailable", () => {
    renderTab({ whatif: { status: "unavailable", reason: "No available KPI is built from a quantity that can be adjusted." } });
    expect(screen.getByText("No available KPI is built from a quantity that can be adjusted.")).toBeInTheDocument();
  });
});

describe("WhatIfTab formula mode", () => {
  it("scales a quantity by a percentage and colours the KPI change by its direction", async () => {
    api.simulate.mockImplementation(async (_id: string, inputs: Record<string, number>) => ({
      output: inputs.revenue ? { kpis: [{ id: "total_revenue", label: "Total revenue", value: 1100, unit: "currency", baseline_value: 1000, delta: 100 }] } : { kpis: [] },
      baseline_output: { kpis: [] }, delta: inputs.revenue ? { total_revenue: 100 } : {}, warnings: [],
    }));
    renderTab(formulaResults);
    expect(await screen.findByText("Move a slider to see how your KPIs would change.")).toBeInTheDocument();
    fireEvent.change(screen.getByRole("slider", { name: "revenue" }), { target: { value: "10" } });
    expect(screen.getByTestId("value-revenue")).toHaveTextContent("+10%");
    const delta = await screen.findByTestId("delta");
    expect(delta).toHaveAttribute("data-tone", "good");
    expect(api.simulate).toHaveBeenLastCalledWith("r1", { revenue: 10 });
    expect(screen.getByText("Recomputed from your KPI formulas — a mechanical what-if, not a prediction")).toBeInTheDocument();
    expect(screen.queryByTestId("typical-revenue")).not.toBeInTheDocument();
  });
});

describe("WhatIfTab guided questions", () => {
  it("offers one-click presets on the top drivers and applies one", async () => {
    renderTab(modelResults);
    await screen.findByTestId("outcome-value");
    const price = screen.getByRole("group", { name: "What if unit_price changes by…" });
    expect(within(price).getAllByRole("button").map((b) => b.textContent)).toEqual(["−25%", "−10%", "+10%", "+25%"]);
    const region = screen.getByRole("group", { name: "What if region is…" });
    expect(within(region).getAllByRole("button").map((b) => b.textContent)).toEqual(["North"]);

    fireEvent.click(within(price).getByRole("button", { name: "+10%" }));
    expect(screen.getByTestId("value-unit_price")).toHaveTextContent("44");
    await waitFor(() => expect(api.simulate).toHaveBeenLastCalledWith("r1", { unit_price: 44 }));
    expect(within(price).getByRole("button", { name: "+10%" })).toHaveAttribute("aria-pressed", "true");

    fireEvent.click(within(region).getByRole("button", { name: "North" }));
    await waitFor(() => expect(api.simulate).toHaveBeenLastCalledWith("r1", { unit_price: 44, region: "North" }));

    fireEvent.click(within(price).getByRole("button", { name: "+10%" })); // click again to undo
    expect(screen.getByTestId("value-unit_price")).toHaveTextContent("40");
  });

  it("keeps the sliders in a collapsed Fine-tune section", async () => {
    renderTab(modelResults);
    await screen.findByTestId("outcome-value");
    const fine = screen.getByTestId("fine-tune");
    expect(fine).not.toHaveAttribute("open");
    expect(within(fine).getByText("Fine-tune inputs")).toBeInTheDocument();
    expect(within(fine).getByRole("slider", { name: "unit_price" })).toBeInTheDocument();
  });
});

const fakePrediction = {
  task: "regression", target: "revenue", primary_metric: "r2", best_model: "linear", baseline_model: "baseline", weak_model: false,
  leaderboard: [{ model: "baseline", metrics: { r2: { mean: 0, std: 0 } } }, { model: "linear", metrics: { r2: { mean: 0.5, std: 0.1 } } }],
};

describe("WhatIfTab outcome range", () => {
  const withRange = { ...sim(5000), output: { value: 5000, range: { low: 4200, high: 5900, level: 0.9 } } };

  it("shows the 90% range, and the time assumption only for time-validated runs", async () => {
    api.simulate.mockResolvedValue(withRange);
    const { unmount } = renderTab(modelResults);
    expect(await screen.findByTestId("outcome-range")).toHaveTextContent("Aims for 9 in 10 times between 4,200 and 5,900");
    expect(screen.queryByTestId("time-assumption")).not.toBeInTheDocument();
    unmount();
    renderTab({ ...modelResults, prediction: { ...fakePrediction, validation: { kind: "time", reason: "Rows are ordered by date" } } });
    await screen.findByTestId("outcome-range");
    expect(screen.getByTestId("time-assumption")).toHaveTextContent("Assumes future data behaves like the past");
  });

  it("shows the model note when the what-if uses a different model", async () => {
    renderTab({ whatif: { ...modelResults.whatif, model_note: "What-if uses the linear model because the deep-learning model needs the GPU backend" } });
    expect(await screen.findByText(/What-if uses the linear model because/)).toBeInTheDocument();
  });
});

describe("WhatIfTab suggestions", () => {
  const found = (over: Record<string, unknown> = {}) => ({
    goal: { change_pct: 10, target_value: 5500 }, current: { value: 5000 }, found: true, already_achieved: false,
    suggestions: [
      { changes: [{ driver: "unit_price", from: 40, to: 60 }], output: { value: 5600, range: { low: 4800, high: 6400, level: 0.9 } }, achieved: true, warnings: [] },
      {
        changes: [{ driver: "unit_price", from: 40, to: 80 }, { driver: "region", from: "South", to: "North" }],
        output: { value: 5800 }, achieved: true, warnings: [{ driver: "unit_price", kind: "near_edge" }],
      },
    ],
    evaluations: 40, note: "Suggestions show associations in your data, not proven causes.", model_note: null,
    ...over,
  });

  it("asks for a percentage goal and lists the options with changes, estimate, range and the association note", async () => {
    api.counterfactual.mockResolvedValue(found());
    renderTab(modelResults);
    await screen.findByTestId("outcome-value");
    fireEvent.click(screen.getByRole("button", { name: "Find ways" }));
    await waitFor(() => expect(api.counterfactual).toHaveBeenCalledWith("r1", {}, { change_pct: 10 }));
    const cards = await screen.findAllByTestId("suggestion");
    expect(cards).toHaveLength(2);
    expect(screen.getByText("Goal: revenue up 10% (about 5,500)")).toBeInTheDocument();
    expect(within(cards[0]).getByText("unit_price: 40 → 60 (+50%)")).toBeInTheDocument();
    expect(within(cards[0]).getByText("Estimated revenue: 5,600 · 90% range 4,800 to 6,400")).toBeInTheDocument();
    expect(within(cards[0]).getByText("Reaches the goal")).toBeInTheDocument();
    expect(within(cards[1]).getByText("region: South → North")).toBeInTheDocument();
    expect(within(cards[1]).getByText(/unit_price is outside the range most of your data covers/)).toBeInTheDocument();
    expect(screen.getByTestId("suggestion-note")).toHaveTextContent("associations in your data, not proven causes");
  });

  it("sends a decrease as a negative percentage and the inputs the user has already set", async () => {
    api.counterfactual.mockResolvedValue(found());
    renderTab(modelResults);
    await screen.findByTestId("outcome-value");
    fireEvent.click(within(screen.getByRole("group", { name: "What if unit_price changes by…" })).getByRole("button", { name: "+25%" }));
    fireEvent.change(screen.getByLabelText(/I want revenue to/), { target: { value: "down" } });
    fireEvent.change(screen.getByLabelText("Percent"), { target: { value: "15" } });
    fireEvent.click(screen.getByRole("button", { name: "Find ways" }));
    await waitFor(() => expect(api.counterfactual).toHaveBeenCalledWith("r1", { unit_price: 50 }, { change_pct: -15 }));
  });

  it("applies an option to the inputs without calling it out of date", async () => {
    api.counterfactual.mockResolvedValue(found());
    renderTab(modelResults);
    await screen.findByTestId("outcome-value");
    fireEvent.click(screen.getByRole("button", { name: "Find ways" }));
    const cards = await screen.findAllByTestId("suggestion");
    fireEvent.click(within(cards[1]).getByRole("button", { name: "Try these inputs" }));
    await waitFor(() => expect(api.simulate).toHaveBeenLastCalledWith("r1", { unit_price: 80, region: "North" }));
    expect(screen.getByTestId("value-unit_price")).toHaveTextContent("80");
    expect(screen.queryByText(/Your inputs changed since these were found/)).not.toBeInTheDocument();
    fireEvent.click(within(screen.getByRole("group", { name: "What if unit_price changes by…" })).getByRole("button", { name: "−25%" }));
    expect(await screen.findByText(/Your inputs changed since these were found/)).toBeInTheDocument();
  });

  it("says plainly when the goal is already met", async () => {
    api.counterfactual.mockResolvedValue(found({ found: false, already_achieved: true, suggestions: [] }));
    renderTab(modelResults);
    await screen.findByTestId("outcome-value");
    fireEvent.click(screen.getByRole("button", { name: "Find ways" }));
    expect(await screen.findByTestId("no-suggestions")).toHaveTextContent("already there");
    expect(screen.queryByTestId("suggestion")).not.toBeInTheDocument();
  });

  it("flags the closest attempt when nothing reaches the goal", async () => {
    api.counterfactual.mockResolvedValue(
      found({ found: false, suggestions: [{ changes: [{ driver: "unit_price", from: 40, to: 110 }], output: { value: 5300 }, achieved: false, warnings: [] }] }),
    );
    renderTab(modelResults);
    await screen.findByTestId("outcome-value");
    fireEvent.click(screen.getByRole("button", { name: "Find ways" }));
    expect(await screen.findByText("Closest we found, does not reach it")).toBeInTheDocument();
  });

  it("shows the backend's reason when suggestions are not possible", async () => {
    const { ApiError } = await import("../../lib/api");
    api.counterfactual.mockRejectedValue(new ApiError(400, "goal_needs_nonzero_base", "A percentage change needs a non-zero current estimate"));
    renderTab(modelResults);
    await screen.findByTestId("outcome-value");
    fireEvent.click(screen.getByRole("button", { name: "Find ways" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("A percentage change needs a non-zero current estimate");
  });

  it("picks a class outcome for class targets", async () => {
    api.simulate.mockResolvedValue({
      output: { predicted_class: "late", probabilities: { late: 0.7, on_time: 0.3 } },
      baseline_output: { predicted_class: "late", probabilities: { late: 0.7, on_time: 0.3 } }, delta: { late: 0, on_time: 0 }, warnings: [],
    });
    api.counterfactual.mockResolvedValue({
      goal: { target_class: "on_time" }, current: { predicted_class: "late" }, found: true, already_achieved: false,
      suggestions: [{ changes: [{ driver: "unit_price", from: 40, to: 20 }], output: { predicted_class: "on_time", probabilities: { late: 0.4, on_time: 0.6 }, likely_set: ["on_time", "late"] }, achieved: true, warnings: [] }],
      evaluations: 10, note: "Suggestions show associations in your data, not proven causes.",
    });
    renderTab({ whatif: { ...modelResults.whatif, task: "classification", target: "late_delivery" } });
    await screen.findByTestId("outcome-value");
    fireEvent.change(await screen.findByLabelText(/I want late_delivery to be/), { target: { value: "on_time" } });
    fireEvent.click(screen.getByRole("button", { name: "Find ways" }));
    await waitFor(() => expect(api.counterfactual).toHaveBeenCalledWith("r1", {}, { target_class: "on_time" }));
    expect(await screen.findByText("Most likely: on_time · chance of on_time: 60% · likely outcomes: on_time, late")).toBeInTheDocument();
  });

  it("offers no suggestions in KPI-formula mode", async () => {
    renderTab(formulaResults);
    await screen.findByText("Move a slider to see how your KPIs would change.");
    expect(screen.queryByRole("button", { name: "Find ways" })).not.toBeInTheDocument();
  });
});
