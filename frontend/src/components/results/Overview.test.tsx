import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { CleaningPayload, QualityIssue, QualityPayload, QualityScores } from "../../lib/results";
import { Overview } from "./Overview";

const q = (overall: number | null, dimensions: QualityScores["dimensions"] = {}, issues: QualityIssue[] = []): QualityScores => ({
  overall, dimensions, issues, row_count: 1, col_count: 1,
});
const cleaning = (summary: Record<string, number>, extra: Partial<CleaningPayload> = {}): CleaningPayload => ({
  rows_before: 10, rows_after: 10, cols_before: 2, cols_after: 2, actions: [], dropped_columns: [], added_columns: [], summary, ...extra,
});
const issue = (column: string, severity: QualityIssue["severity"], pct: number, kind = "outliers"): QualityIssue => ({
  column, issue: kind, count: 1, pct, severity,
});
const noop = () => {};

describe("Overview score card", () => {
  it("shows before -> after, delta chip, and notes", () => {
    const quality: QualityPayload = { before: q(88.4), after: q(97), delta: 8.6 };
    render(<Overview quality={quality} cleaning={cleaning({ impute_median: 3, impute_mode: 2 })} onOpenTab={noop} />);
    expect(screen.getByText("88.4")).toBeInTheDocument();
    expect(screen.getByText("97.0")).toBeInTheDocument();
    expect(screen.getByText("▲ +8.6 from before").className).toMatch(/text-success/);
    expect(screen.getByRole("img", { name: "Data quality score 97.0 out of 100" })).toBeInTheDocument();
    expect(screen.getByTestId("before-marker")).toBeInTheDocument();
    expect(screen.getByText("Includes 5 imputed values · before cleaning: 88.4")).toBeInTheDocument();
  });

  it("shows a danger chip for a negative delta and hides it when null", () => {
    const { rerender } = render(<Overview quality={{ before: q(80), after: q(70), delta: -10 }} cleaning={cleaning({})} onOpenTab={noop} />);
    expect(screen.getByText("▼ -10.0 from before").className).toMatch(/text-danger/);
    rerender(<Overview quality={{ before: q(null), after: q(70), delta: null }} cleaning={cleaning({})} onOpenTab={noop} />);
    expect(screen.queryByText(/from before/)).not.toBeInTheDocument();
    expect(screen.getAllByTitle("Not enough data").length).toBeGreaterThan(0);
  });

  it("never rounds 99.5 up to 100", () => {
    render(<Overview quality={{ before: q(90), after: q(99.5), delta: 9.5 }} cleaning={cleaning({})} onOpenTab={noop} />);
    expect(screen.getByText("99.5")).toBeInTheDocument();
    expect(screen.queryByText("100.0")).not.toBeInTheDocument();
  });

  it("says Not enough data when the overall score is null", () => {
    render(<Overview quality={{ before: q(null), after: q(null), delta: null }} cleaning={cleaning({})} onOpenTab={noop} />);
    expect(screen.getByText("Not enough data")).toBeInTheDocument();
  });

  it("marks a missing dimension side with a dash", () => {
    const quality: QualityPayload = { before: q(80, { completeness: 80 }), after: q(90, { completeness: 90, validity: 95 }), delta: 10 };
    render(<Overview quality={quality} cleaning={cleaning({})} onOpenTab={noop} />);
    const row = screen.getByText("Validity").closest("li")!;
    expect(within(row).getByTitle("Not enough data")).toHaveTextContent("—");
    expect(within(row).getByText("95.0")).toBeInTheDocument();
    expect(screen.queryByText("Timeliness")).not.toBeInTheDocument();
  });

  it("shows only the before score, labelled, when cleaning failed", () => {
    const quality: QualityPayload = { before: q(72.5, { completeness: 72.5 }), after: null, delta: null };
    render(<Overview quality={quality} cleaning={null} onOpenTab={noop} />);
    expect(screen.getAllByText("72.5").length).toBeGreaterThan(0);
    expect(screen.getByText("Before cleaning — cleaning failed")).toBeInTheDocument();
    expect(screen.queryByText(/from before/)).not.toBeInTheDocument();
    expect(screen.queryByTestId("before-marker")).not.toBeInTheDocument();
    expect(screen.queryByText(/before cleaning:/)).not.toBeInTheDocument();
  });

  it("omits the note when nothing was imputed or dropped", () => {
    render(<Overview quality={{ before: q(90), after: q(90), delta: 0 }} cleaning={cleaning({})} onOpenTab={noop} />);
    expect(screen.queryByText(/before cleaning:/)).not.toBeInTheDocument();
    expect(screen.getByText("No change from before")).toBeInTheDocument();
  });

  it("mentions dropped columns", () => {
    render(
      <Overview quality={{ before: q(80), after: q(90), delta: 10 }} cleaning={cleaning({}, { dropped_columns: ["a", "b"] })} onOpenTab={noop} />,
    );
    expect(screen.getByText("2 columns dropped · before cleaning: 80.0")).toBeInTheDocument();
  });
});

describe("Overview tiles", () => {
  const quality: QualityPayload = { before: q(80), after: q(90), delta: 10 };

  it("shows counts and sub-texts", () => {
    const c = cleaning(
      { drop_duplicates: 6, impute_median: 15, flag_outliers: 217 },
      { rows_before: 10, rows_after: 5, cols_before: 2, cols_after: 4, added_columns: ["a_missing", "b_missing"], dropped_columns: ["z"] },
    );
    render(<Overview quality={quality} cleaning={c} onOpenTab={noop} />);
    expect(screen.getByText("−6 duplicates")).toBeInTheDocument();
    expect(screen.getByText("+2 flag columns · 1 dropped")).toBeInTheDocument();
    expect(screen.getByText("75.0% of cells")).toBeInTheDocument();
    expect(screen.getAllByText("217")).toHaveLength(2); // tile + checklist
    expect(screen.getByText("Flagged, never removed")).toBeInTheDocument();
  });

  it("omits zero parts", () => {
    const { unmount } = render(
      <Overview quality={quality} cleaning={cleaning({ drop_duplicates: 1 }, { added_columns: ["x"] })} onOpenTab={noop} />,
    );
    expect(screen.getByText("−1 duplicate")).toBeInTheDocument();
    expect(screen.getByText("+1 flag column")).toBeInTheDocument();
    unmount();
    render(<Overview quality={quality} cleaning={cleaning({})} onOpenTab={noop} />);
    expect(screen.getByText("No duplicates")).toBeInTheDocument();
    expect(screen.getByText("No column changes")).toBeInTheDocument();
  });
});

describe("Overview cleaning checklist", () => {
  it("lists actions with labels and counts, and links to the report", () => {
    const onOpenTab = vi.fn();
    render(<Overview quality={null} cleaning={cleaning({ flag_outliers: 4, drop_duplicates: 6 })} onOpenTab={onOpenTab} />);
    const items = screen.getAllByRole("listitem").map((li) => li.textContent);
    expect(items).toEqual(["Removed duplicate rows6", "Flagged outliers4"]);
    fireEvent.click(screen.getByRole("button", { name: /View cleaning report/ }));
    expect(onOpenTab).toHaveBeenCalledWith("cleaning");
  });

  it("shows the empty state when nothing changed", () => {
    render(<Overview quality={null} cleaning={cleaning({})} onOpenTab={noop} />);
    expect(screen.getByText("No changes were needed — your data was already clean.")).toBeInTheDocument();
  });
});

describe("Overview top issues", () => {
  it("shows the top 3 by severity then pct, and links to the quality tab", () => {
    const onOpenTab = vi.fn();
    const issues = [
      issue("low_col", "low", 90), issue("med_small", "medium", 5), issue("high_col", "high", 1),
      issue("med_big", "medium", 20), issue("med_mid", "medium", 10),
    ];
    render(<Overview quality={{ before: q(80), after: q(90, {}, issues), delta: 10 }} cleaning={cleaning({})} onOpenTab={onOpenTab} />);
    const rows = screen.getAllByText(/_col$|med_/).map((e) => e.textContent);
    expect(rows).toEqual(["high_col", "med_big", "med_mid"]);
    fireEvent.click(screen.getByRole("button", { name: /View all issues/ }));
    expect(onOpenTab).toHaveBeenCalledWith("quality");
  });

  it("shows the empty state", () => {
    render(<Overview quality={{ before: q(80), after: q(90), delta: 10 }} cleaning={cleaning({})} onOpenTab={noop} />);
    expect(screen.getByText("No data quality issues remain")).toBeInTheDocument();
  });

  it("uses before issues with a note when cleaning failed", () => {
    render(<Overview quality={{ before: q(70, {}, [issue("raw", "high", 3)]), after: null, delta: null }} cleaning={null} onOpenTab={noop} />);
    expect(screen.getByText("raw")).toBeInTheDocument();
    expect(screen.getByText("From the original data (cleaning failed)")).toBeInTheDocument();
  });
});

describe("Overview KPI strip", () => {
  const k = (id: string, ok = true) => ({
    id, label: `KPI ${id}`, description: "d", unit: "count", direction: "neutral" as const, formula: "count(x)",
    status: ok ? ("ok" as const) : ("unavailable" as const), value: ok ? 5 : undefined, reason: ok ? undefined : "missing x",
  });
  const quality: QualityPayload = { before: q(80), after: q(90), delta: 10 };

  it("shows the first four available KPIs and opens the KPIs tab", () => {
    const onOpen = vi.fn();
    render(<Overview quality={quality} cleaning={null} kpis={[k("a", false), k("b"), k("c"), k("d"), k("e"), k("f")]} onOpenTab={onOpen} />);
    const strip = screen.getByRole("region", { name: "Key metrics" });
    expect(within(strip).getAllByRole("article").map((a) => a.getAttribute("aria-label"))).toEqual(["KPI b", "KPI c", "KPI d", "KPI e"]);
    fireEvent.click(within(strip).getByRole("button", { name: /View all KPIs/ }));
    expect(onOpen).toHaveBeenCalledWith("kpis");
  });

  it("omits the strip when no KPI is available", () => {
    render(<Overview quality={quality} cleaning={null} kpis={[k("a", false)]} onOpenTab={noop} />);
    expect(screen.queryByRole("region", { name: "Key metrics" })).not.toBeInTheDocument();
  });
});
