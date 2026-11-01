import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import AnalyzePage from "./AnalyzePage";

const api = vi.hoisted(() => ({
  createRun: vi.fn(),
  getTargets: vi.fn(),
  getForecastMetrics: vi.fn(),
}));

vi.mock("../lib/datasets", async (orig) => ({
  ...(await orig<typeof import("../lib/datasets")>()),
  getDataset: async () => ({ id: "d1", original_name: "orders.csv", niches: ["sales_retail"], profile: { columns: { revenue: { type: "numeric", role: "revenue" }, note: { type: "numeric", role: null } } } }),
}));
vi.mock("../lib/runs", async (orig) => ({
  ...(await orig<typeof import("../lib/runs")>()),
  getFeatures: async () => [
    { id: "prediction", label: "Prediction", description: "", group: "predictive", available: true, supported: true, reason: null },
    { id: "forecast", label: "Forecast", description: "", group: "predictive", available: true, supported: true, reason: null },
  ],
  createRun: api.createRun,
}));
vi.mock("../lib/predictions", async (orig) => ({ ...(await orig<typeof import("../lib/predictions")>()), getTargets: api.getTargets, getForecastMetrics: api.getForecastMetrics }));

const renderPage = () =>
  render(
    <MemoryRouter initialEntries={["/datasets/d1/analyze"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <Routes>
        <Route path="/datasets/:id/analyze" element={<AnalyzePage />} />
        <Route path="/runs/:id" element={<p>run page</p>} />
      </Routes>
    </MemoryRouter>,
  );

beforeEach(() => {
  api.getForecastMetrics.mockReset().mockResolvedValue({
    metrics: [{ value: "total_revenue", label: "Total revenue" }, { value: "revenue", label: "revenue" }],
    granularity: "month",
  });
  api.createRun.mockReset().mockResolvedValue({ id: "r1" });
  api.getTargets.mockReset().mockResolvedValue([
    { column: "revenue", task: "regression", role: "revenue", reason: "x" },
    { column: "note", task: "regression", role: null, reason: "y" },
  ]);
});

describe("AnalyzePage predictive options", () => {
  it("does not pre-select Prediction; once chosen it sends the pre-picked target and the forecast options", async () => {
    renderPage();
    await screen.findByRole("checkbox", { name: /^Prediction/ });
    expect(screen.getByRole("checkbox", { name: /^Prediction/ })).not.toBeChecked();
    expect(screen.getByRole("checkbox", { name: /^Forecast/ })).toBeChecked();
    expect(screen.queryByLabelText("Column to predict")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("checkbox", { name: /^Prediction/ }));
    const picker = await screen.findByLabelText("Column to predict");
    await waitFor(() => expect(picker).toHaveValue("revenue"));
    await waitFor(() => expect(screen.getByTestId("horizon-label")).toHaveTextContent("3 months"));
    fireEvent.change(screen.getByRole("slider", { name: /How far ahead/ }), { target: { value: "6" } });
    expect(screen.getByTestId("horizon-label")).toHaveTextContent("6 months");
    fireEvent.click(screen.getByRole("button", { name: "Run analysis" }));
    await waitFor(() => expect(api.createRun).toHaveBeenCalled());
    expect(api.createRun).toHaveBeenCalledWith("d1", ["forecast", "prediction"], { prediction: { target: "revenue" }, forecast: { horizon: 6 } });
  });

  it("offers the KPIs and additive columns the backend lists as forecast metrics", async () => {
    renderPage();
    const metric = await screen.findByLabelText("What to forecast");
    await waitFor(() => expect(Array.from((metric as HTMLSelectElement).options).map((o) => o.value)).toEqual(["", "total_revenue", "revenue"]));
  });

  it("shows the selection count in the sticky bar, with the hint as the disabled button title", async () => {
    api.getTargets.mockResolvedValue([]);
    renderPage();
    await screen.findByRole("checkbox", { name: /^Prediction/ });
    const bar = screen.getByRole("region", { name: "Actions" });
    expect(bar).toHaveTextContent("1 analysis selected");
    expect(within(bar).getByRole("button", { name: "Run analysis" })).toBeEnabled();
    fireEvent.click(screen.getByRole("checkbox", { name: /^Prediction/ }));
    expect(bar).toHaveTextContent("2 analyses selected");
    await screen.findByText(/No column in this dataset can be predicted/);
    expect(within(bar).getByRole("button", { name: "Run analysis" })).toBeDisabled();
    expect(within(bar).getByRole("button", { name: "Run analysis" })).toHaveAttribute("title", "Choose a column to predict.");
  });

  it("Select all and Clear sit in the checklist header", async () => {
    renderPage();
    await screen.findByRole("checkbox", { name: /^Prediction/ });
    fireEvent.click(screen.getByRole("button", { name: "Clear" }));
    expect(screen.getByRole("region", { name: "Actions" })).toHaveTextContent("0 analyses selected");
    fireEvent.click(screen.getByRole("button", { name: "Select all available" }));
    expect(screen.getByRole("region", { name: "Actions" })).toHaveTextContent("2 analyses selected");
  });

  it("keeps Run disabled while prediction is selected and no target is set", async () => {
    api.getTargets.mockResolvedValue([]);
    renderPage();
    fireEvent.click(await screen.findByRole("checkbox", { name: /^Prediction/ }));
    await screen.findByText(/No column in this dataset can be predicted/);
    expect(screen.getByRole("button", { name: "Run analysis" })).toBeDisabled();
    expect(screen.getByText("Choose a column to predict.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("checkbox", { name: /^Prediction/ }));
    expect(screen.getByRole("button", { name: "Run analysis" })).toBeEnabled();
  });
});
