import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ResultsTabs } from "./ResultsTabs";

vi.mock("./CleaningReport", () => ({
  CleaningReport: () => {
    throw new Error("render failed");
  },
}));

const cleaning = {
  rows_before: 1, rows_after: 1, cols_before: 1, cols_after: 1, actions: [], dropped_columns: [], added_columns: [], summary: {},
};

describe("ResultsTabs error boundary", () => {
  afterEach(() => vi.restoreAllMocks());

  it("shows a fallback with Reload for a broken tab, and other tabs still work", () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    render(
      <MemoryRouter initialEntries={["/runs/r1?tab=cleaning"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <ResultsTabs results={{ cleaning }} />
      </MemoryRouter>,
    );
    expect(screen.getByText("This tab couldn't be displayed")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reload" })).toBeInTheDocument();
    expect(screen.getAllByRole("tab").length).toBeGreaterThan(1); // the tab bar is outside the boundary
    fireEvent.click(screen.getByRole("tab", { name: "Data Quality" }));
    expect(screen.queryByText("This tab couldn't be displayed")).not.toBeInTheDocument();
    expect(screen.getByText("Data quality not available")).toBeInTheDocument();
  });
});
