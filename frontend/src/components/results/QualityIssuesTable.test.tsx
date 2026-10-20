import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { QualityIssue } from "../../lib/results";
import { QualityIssuesTable } from "./QualityIssuesTable";

const issue = (column: string, severity: QualityIssue["severity"], pct: number): QualityIssue => ({
  column,
  issue: "missing",
  count: 1,
  pct,
  severity,
});

describe("QualityIssuesTable", () => {
  it("sorts by severity (high first) then by percentage descending", () => {
    render(
      <QualityIssuesTable
        issues={[issue("a", "low", 4), issue("b", "high", 25), issue("c", "medium", 6), issue("d", "high", 40), issue("e", "medium", 12)]}
      />,
    );
    const rows = within(screen.getByRole("table")).getAllByRole("row").slice(1);
    expect(rows.map((r) => within(r).getAllByRole("cell")[0].textContent)).toEqual(["d", "b", "e", "c", "a"]);
    expect(within(rows[0]).getByText("High")).toBeInTheDocument();
  });

  it("shows an empty message when there are no issues", () => {
    render(<QualityIssuesTable issues={[]} />);
    expect(screen.getByText(/No data quality issues/)).toBeInTheDocument();
  });
});
