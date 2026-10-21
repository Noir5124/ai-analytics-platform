import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { CleaningPayload } from "../../lib/results";
import { CleaningSummary } from "./CleaningSummary";

const cleaning = (actions: CleaningPayload["actions"], summary: Record<string, number>): CleaningPayload => ({
  rows_before: 5000, rows_after: 5000, cols_before: 6, cols_after: 4, actions, dropped_columns: [], added_columns: [], summary,
});
const drop = (column: string) => ({ action: "drop_column", column, rows_affected: 5000, detail: "60.0% missing, above the 40% limit" });

describe("CleaningSummary", () => {
  it("shows dropped columns as a column count, not the row count", () => {
    render(<CleaningSummary cleaning={cleaning([drop("notes")], { drop_column: 5000, impute_median: 12 })} onOpen={() => {}} />);
    const row = screen.getByText("Dropped column (too many missing)").closest("li") as HTMLElement;
    expect(row).toHaveTextContent("1 column");
    expect(row).not.toHaveTextContent("5,000");
    expect(screen.getByText("Filled missing values (median)").closest("li")).toHaveTextContent("12");
  });

  it("pluralises several dropped columns", () => {
    render(<CleaningSummary cleaning={cleaning([drop("a"), drop("b")], { drop_column: 10000 })} onOpen={() => {}} />);
    expect(screen.getByText("Dropped column (too many missing)").closest("li")).toHaveTextContent("2 columns");
  });
});
