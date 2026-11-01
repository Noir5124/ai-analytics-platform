import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import type { QualityIssue, QualityScores } from "../../lib/results";
import { ResultsTabs } from "./ResultsTabs";

vi.mock("./QualityDimensions", () => ({ QualityDimensions: () => <div>dimensions-chart</div> }));

const issue = (column: string): QualityIssue => ({ column, issue: "missing", count: 3, pct: 30, severity: "high" });
const scores = (issues: QualityIssue[]): QualityScores => ({
  overall: 70, dimensions: { completeness: 70 }, issues, row_count: 10, col_count: 2,
});

function renderTabs(results: Record<string, unknown>) {
  return render(
    <MemoryRouter initialEntries={["/runs/r1?tab=quality"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <ResultsTabs results={results} />
    </MemoryRouter>,
  );
}

describe("ResultsTabs quality tab", () => {
  it("lists the after-cleaning issues normally", () => {
    renderTabs({ quality: { before: scores([issue("raw_col")]), after: scores([issue("left_col")]), delta: 1 } });
    expect(screen.getByRole("heading", { name: "Issues found" })).toBeInTheDocument();
    expect(screen.getByText("left_col")).toBeInTheDocument();
    expect(screen.queryByText("raw_col")).not.toBeInTheDocument();
  });

  it("uses the before issues, labelled, when cleaning failed", () => {
    renderTabs({
      quality: {
        before: scores([issue("raw_col")]), after: null, delta: null,
        warnings: ["cleaning failed — scored raw data"],
      },
    });
    expect(screen.getByRole("heading", { name: "Issues found in the original data (cleaning failed)" })).toBeInTheDocument();
    expect(screen.getByText("raw_col")).toBeInTheDocument();
    expect(screen.getByText("cleaning failed — scored raw data")).toBeInTheDocument();
  });
});

describe("ResultsTabs tab set", () => {
  const kpis = { kpis: [], time_column: null, granularity: null };

  function renderAt(tab: string, props: { features?: string[]; results?: Record<string, unknown> }) {
    return render(
      <MemoryRouter initialEntries={[`/runs/r1?tab=${tab}`]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <ResultsTabs results={props.results ?? {}} features={props.features} datasetId="d1" />
      </MemoryRouter>,
    );
  }

  it("shows KPIs and Analytics tabs, in order, only for the selected features", () => {
    renderAt("overview", { features: ["data_quality", "kpis", "trends"], results: { kpis } });
    expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual(["Overview", "KPIs", "Analytics", "Data Quality", "Cleaning Report"]);
  });

  it("hides them for a quality-only run", () => {
    renderAt("overview", { features: ["data_quality"] });
    expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual(["Overview", "Data Quality", "Cleaning Report"]);
  });

  it("explains a tab reached by URL that the run did not include", () => {
    renderAt("kpis", { features: ["data_quality"] });
    expect(screen.getByText("This run didn't include KPIs")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Run again" })).toHaveAttribute("href", "/datasets/d1/analyze");
  });
});

describe("ResultsTabs bar", () => {
  it("is sticky, keeps the tablist role, and reports only the visible tabs", () => {
    const seen: { id: string; label: string }[][] = [];
    render(
      <MemoryRouter initialEntries={["/runs/r1"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <ResultsTabs results={{}} features={["kpis"]} onTabsChange={(t) => seen.push(t)} />
      </MemoryRouter>,
    );
    const list = screen.getByRole("tablist");
    expect(list.className).toContain("sticky");
    expect(seen.at(-1)?.map((t) => t.id)).toEqual(["overview", "kpis", "quality", "cleaning"]);
    const tabs = screen.getAllByRole("tab");
    fireEvent.keyDown(tabs[0], { key: "ArrowRight" });
    expect(screen.getByRole("tab", { name: "KPIs" })).toHaveAttribute("aria-selected", "true");
  });
});
