import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { CleaningPayload } from "../../lib/results";
import { CleaningReport } from "./CleaningReport";

const cleaning: CleaningPayload = {
  rows_before: 100,
  rows_after: 98,
  cols_before: 5,
  cols_after: 6,
  actions: [
    { action: "impute_median", column: "price", rows_affected: 3, detail: "Filled 3 missing values with the median (12.5)" },
    { action: "drop_duplicates", column: null, rows_affected: 2, detail: "Removed 2 duplicate rows" },
    { action: "drop_column", column: "notes", rows_affected: 80, detail: "80.0% missing, above the 40% limit" },
  ],
  dropped_columns: ["notes"],
  added_columns: ["price_was_missing"],
  summary: { impute_median: 3, drop_duplicates: 2, drop_column: 80 },
};

describe("CleaningReport", () => {
  it("lists actions with readable labels, columns and counts", () => {
    render(<CleaningReport cleaning={cleaning} />);
    const table = screen.getByRole("table");
    expect(table).toHaveTextContent("Filled missing values (median)");
    expect(table).toHaveTextContent("Removed duplicate rows");
    expect(table).toHaveTextContent("Dropped column (too many missing)");
    expect(table).toHaveTextContent("price");
    expect(table).toHaveTextContent("Filled 3 missing values with the median (12.5)");
    expect(table).not.toHaveTextContent("impute_median");
  });

  it("shows summary chips per action", () => {
    render(<CleaningReport cleaning={cleaning} />);
    expect(screen.getByLabelText("Cleaning summary")).toHaveTextContent("Removed duplicate rows");
  });

  it("lists dropped and added columns", () => {
    render(<CleaningReport cleaning={cleaning} />);
    expect(screen.getByLabelText("Dropped columns")).toHaveTextContent("notes");
    expect(screen.getByLabelText("Added columns")).toHaveTextContent("price_was_missing");
  });

  it("shows an empty state when nothing needed cleaning", () => {
    render(<CleaningReport cleaning={{ ...cleaning, actions: [], dropped_columns: [], added_columns: [], summary: {} }} />);
    expect(screen.getByText("Nothing needed cleaning")).toBeInTheDocument();
  });
});

describe("dropped column counts", () => {
  it("counts columns, not rows, in the summary chips", () => {
    render(<CleaningReport cleaning={cleaning} />);
    const chips = screen.getByLabelText("Cleaning summary");
    expect(chips).toHaveTextContent("Dropped column (too many missing)1 column");
    expect(chips).not.toHaveTextContent("80");
  });
});
