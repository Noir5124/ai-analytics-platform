import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { RunOut } from "../lib/runs";
import { PaletteProvider, usePalette } from "../components/palette/PaletteProvider";
import RunPage from "./RunPage";

const state: { run?: RunOut; results?: unknown; isError?: boolean } = {};

vi.mock("../lib/runs", async (orig) => ({
  ...(await orig<typeof import("../lib/runs")>()),
  useRun: () => ({ data: state.run, isError: state.isError ?? false }),
  useRunResults: () => ({ data: state.results, isError: false }),
}));
vi.mock("../components/chat/ChatDrawer", () => ({
  ChatDrawer: ({ open, onCite }: { open: boolean; onCite: (tab: string) => void }) =>
    open ? (
      <div>
        chat-drawer
        <button onClick={() => onCite("kpis")}>cite-kpis</button>
      </div>
    ) : null,
}));
vi.mock("../components/results/ResultsTabs", () => ({ ResultsTabs: () => <div>results-tabs</div> }));

const base: RunOut = {
  id: "r1",
  dataset_id: "d1",
  dataset_name: "sales.csv",
  niches: ["finance"],
  status: "done",
  progress: 100,
  created_at: "2026-10-20T10:00:00Z",
  finished_at: "2026-10-20T10:01:00Z",
  features: ["data_quality"],
  current_stage: null,
  error: null,
  stage_errors: {},
  stages: [
    { module: "cleaning", label: "Cleaning", status: "done" },
    { module: "quality", label: "Data quality", status: "failed" },
  ],
};

function Probe() {
  const { assistant } = usePalette();
  return <span data-testid="palette-assistant">{assistant ? "registered" : "none"}</span>;
}

function renderPage(path = "/runs/r1") {
  return render(
    <PaletteProvider>
      <MemoryRouter initialEntries={[path]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <Probe />
        <Routes>
          <Route path="/runs/:id" element={<RunPage />} />
        </Routes>
      </MemoryRouter>
    </PaletteProvider>,
  );
}

describe("RunPage", () => {
  beforeEach(() => {
    state.run = base;
    state.results = undefined;
    state.isError = false;
  });

  it("shows the failure message and a retry link back to the analyze page", () => {
    state.run = { ...base, status: "failed", error: "interrupted by restart" };
    renderPage();
    expect(screen.getByText("interrupted by restart")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to dataset" })).toHaveAttribute("href", "/datasets/d1/analyze");
    expect(screen.queryByText("results-tabs")).not.toBeInTheDocument();
  });

  it("lists stage errors by stage label on a partial run and still shows results", () => {
    state.run = { ...base, status: "partial", stage_errors: { quality: "boom" } };
    state.results = { cleaning: {} };
    renderPage();
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("Data quality: boom");
    expect(screen.getByText("results-tabs")).toBeInTheDocument();
  });

  it("says Run not found only when the load failed and there is no run", () => {
    state.run = undefined;
    state.isError = true;
    renderPage();
    expect(screen.getByText("Run not found")).toBeInTheDocument();
  });

  it("keeps showing a loaded run when a background refetch errors", () => {
    state.isError = true;
    state.results = { cleaning: {} };
    renderPage();
    expect(screen.queryByText("Run not found")).not.toBeInTheDocument();
    expect(screen.getByText("results-tabs")).toBeInTheDocument();
  });

  it("renders the results tabs for a done run", () => {
    state.results = { cleaning: {} };
    renderPage();
    expect(screen.getByText("results-tabs")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("opens the assistant from the header button and from ?chat=1", () => {
    state.results = { cleaning: {} };
    const { unmount } = renderPage();
    expect(screen.queryByText("chat-drawer")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Ask the assistant/ }));
    expect(screen.getByText("chat-drawer")).toBeInTheDocument();
    unmount();
    renderPage("/runs/r1?chat=1");
    expect(screen.getByText("chat-drawer")).toBeInTheDocument();
  });

  it("puts Run again before Ask the assistant, shows niches and status, and unregisters on unmount", () => {
    state.results = { cleaning: {} };
    const { unmount } = renderPage();
    const run = screen.getByRole("link", { name: /Run again/ });
    const ask = screen.getByRole("button", { name: /Ask the assistant/ });
    expect(run).toHaveAttribute("href", "/datasets/d1/analyze");
    expect(run.compareDocumentPosition(ask) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.getByText(/Finance · Done/)).toBeInTheDocument();
    expect(screen.getByTestId("palette-assistant")).toHaveTextContent("registered");
    unmount();
  });

  it("registers the assistant with the palette only for a finished run", () => {
    state.run = { ...base, status: "running" };
    renderPage();
    expect(screen.getByTestId("palette-assistant")).toHaveTextContent("none");
  });

  it("offers no assistant while the run is unfinished", () => {
    state.run = { ...base, status: "running" };
    renderPage("/runs/r1?chat=1");
    expect(screen.queryByRole("button", { name: /Ask the assistant/ })).not.toBeInTheDocument();
    expect(screen.queryByText("chat-drawer")).not.toBeInTheDocument();
  });

  it.each([
    [true, false],
    [false, true],
  ])("a citation on a small screen (%s) closes the drawer: %s", (small, stays) => {
    vi.stubGlobal("matchMedia", () => ({ matches: small }));
    state.results = { cleaning: {} };
    renderPage("/runs/r1?chat=1");
    fireEvent.click(screen.getByRole("button", { name: "cite-kpis" }));
    expect(screen.queryByText("chat-drawer") !== null).toBe(stays);
    vi.unstubAllGlobals();
  });
});
