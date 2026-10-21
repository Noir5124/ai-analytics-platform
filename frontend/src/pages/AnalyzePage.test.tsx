import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import AnalyzePage from "./AnalyzePage";

const api = vi.hoisted(() => ({
  createRun: vi.fn(),
  getTargets: vi.fn(),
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
vi.mock("../lib/predictions", async (orig) => ({ ...(await orig<typeof import("../lib/predictions")>()), getTargets: api.getTargets }));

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
  api.createRun.mockReset().mockResolvedValue({ id: "r1" });
  api.getTargets.mockReset().mockResolvedValue([
    { column: "revenue", task: "regression", role: "revenue", reason: "x" },
    { column: "note", task: "regression", role: null, reason: "y" },
  ]);
});

describe("AnalyzePage predictive options", () => {
  it("pre-picks the best target, offers additive forecast metrics and sends the options", async () => {
    renderPage();
    const picker = await screen.findByLabelText("Column to predict");
    await waitFor(() => expect(picker).toHaveValue("revenue"));
    const metric = screen.getByLabelText("What to forecast");
    expect(Array.from((metric as HTMLSelectElement).options).map((o) => o.value)).toEqual(["", "revenue"]);
    expect(screen.getByTestId("horizon-label")).toHaveTextContent("3 periods");
    fireEvent.change(screen.getByRole("slider", { name: /How far ahead/ }), { target: { value: "6" } });
    fireEvent.click(screen.getByRole("button", { name: "Run analysis" }));
    await waitFor(() => expect(api.createRun).toHaveBeenCalled());
    expect(api.createRun).toHaveBeenCalledWith("d1", ["prediction", "forecast"], { prediction: { target: "revenue" }, forecast: { horizon: 6 } });
  });

  it("keeps Run disabled while prediction is selected and no target is set", async () => {
    api.getTargets.mockResolvedValue([]);
    renderPage();
    await screen.findByText(/No column in this dataset can be predicted/);
    expect(screen.getByRole("button", { name: "Run analysis" })).toBeDisabled();
    expect(screen.getByText("Choose a column to predict.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("checkbox", { name: /^Prediction/ }));
    expect(screen.getByRole("button", { name: "Run analysis" })).toBeEnabled();
  });
});
