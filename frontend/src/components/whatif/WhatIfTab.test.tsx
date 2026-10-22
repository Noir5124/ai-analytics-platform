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
