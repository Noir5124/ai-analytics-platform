import { render, screen } from "@testing-library/react";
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
