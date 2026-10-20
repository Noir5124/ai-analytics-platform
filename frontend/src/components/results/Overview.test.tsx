import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { CleaningPayload, QualityPayload, QualityScores } from "../../lib/results";
import { Overview } from "./Overview";

const q = (overall: number | null): QualityScores => ({ overall, dimensions: {}, issues: [], row_count: 1, col_count: 1 });
const cleaning = (summary: Record<string, number>): CleaningPayload => ({
  rows_before: 10, rows_after: 10, cols_before: 2, cols_after: 2, actions: [], dropped_columns: [], added_columns: [], summary,
});

describe("Overview", () => {
  it("notes imputed values and the before-cleaning score", () => {
    const quality: QualityPayload = { before: q(88.4), after: q(97), delta: 8.6 };
    render(<Overview quality={quality} cleaning={cleaning({ impute_median: 3, impute_mode: 2 })} />);
    expect(screen.getByText("Includes 5 imputed values · before cleaning: 88.4")).toBeInTheDocument();
  });

  it("says not enough data when the before score is null", () => {
    const quality: QualityPayload = { before: q(null), after: q(97), delta: null };
    render(<Overview quality={quality} cleaning={cleaning({ impute_mode: 1 })} />);
    expect(screen.getByText(/before cleaning: not enough data/)).toBeInTheDocument();
  });

  it("mentions dropped columns and omits zero parts", () => {
    const quality: QualityPayload = { before: q(80), after: q(90), delta: 10 };
    const dropped = { ...cleaning({}), dropped_columns: ["a", "b"] };
    render(<Overview quality={quality} cleaning={dropped} />);
    expect(screen.getByText("2 columns dropped · before cleaning: 80.0")).toBeInTheDocument();
  });

  it("shows the before score, labelled, with no delta chip when cleaning failed", () => {
    const quality: QualityPayload = {
      before: q(72.5), after: null, delta: null, warnings: ["cleaning failed — scored raw data"],
    };
    render(<Overview quality={quality} cleaning={null} />);
    expect(screen.getByText("72.5")).toBeInTheDocument();
    expect(screen.getByText("Before cleaning — cleaning failed")).toBeInTheDocument();
    expect(screen.queryByText(/from before/)).not.toBeInTheDocument();
  });

  it("omits the note when nothing was imputed", () => {
    const quality: QualityPayload = { before: q(90), after: q(90), delta: 0 };
    render(<Overview quality={quality} cleaning={cleaning({})} />);
    expect(screen.queryByText(/imputed values/)).not.toBeInTheDocument();
  });
});
