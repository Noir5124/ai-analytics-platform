import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { QualityScores } from "../../lib/results";
import { axisTicks, QualityDimensions, scoreDomain } from "./QualityDimensions";

const scores = (dimensions: QualityScores["dimensions"]): QualityScores => ({
  overall: 90,
  dimensions,
  issues: [],
  row_count: 10,
  col_count: 2,
});

describe("scoreDomain", () => {
  it("zooms to the data range, snapped to multiples of 5", () => {
    expect(scoreDomain([97.2, 100])).toEqual([95, 100]);
    expect(scoreDomain([88.1, 92])).toEqual([85, 100]);
    expect(scoreDomain([30, 90])).toEqual([25, 100]);
  });
  it("clamps at zero", () => {
    expect(scoreDomain([1, 50])).toEqual([0, 100]);
  });
  it("uses [90, 100] when every score is 100", () => {
    expect(scoreDomain([100, 100, 100])).toEqual([90, 100]);
  });
  it("produces 3-6 ticks including both ends", () => {
    const t = axisTicks([85, 100]);
    expect(t[0]).toBe(85);
    expect(t.at(-1)).toBe(100);
    expect(t.length).toBeGreaterThanOrEqual(3);
  });
});

describe("QualityDimensions", () => {
  it("renders one labelled row per present dimension with change text", () => {
    render(
      <QualityDimensions
        before={scores({ completeness: 97.2, validity: 99.6, uniqueness: 90 })}
        after={scores({ completeness: 100, validity: 99.6, uniqueness: 88.8 })}
      />,
    );
    expect(screen.getByLabelText("Completeness: before 97.2, after 100.0, change +2.8")).toBeInTheDocument();
    expect(screen.getByLabelText("Validity: before 99.6, after 99.6, change none")).toBeInTheDocument();
    expect(screen.getByLabelText("Uniqueness: before 90.0, after 88.8, change −1.2")).toBeInTheDocument();
    expect(screen.getByText("No change")).toBeInTheDocument();
    expect(screen.getByText("Cells that are filled in")).toBeInTheDocument();
  });

  it("colours the line and change text by direction", () => {
    render(
      <QualityDimensions
        before={scores({ completeness: 90, validity: 95, uniqueness: 80 })}
        after={scores({ completeness: 95, validity: 90, uniqueness: 80 })}
      />,
    );
    expect(screen.getByTestId("line-completeness")).toHaveClass("bg-success");
    expect(screen.getByTestId("line-validity")).toHaveClass("bg-danger");
    expect(screen.queryByTestId("line-uniqueness")).not.toBeInTheDocument(); // equal: single dot, no line
    expect(screen.getByText("+5.0")).toHaveClass("text-success");
    expect(screen.getByText("−5.0")).toHaveClass("text-danger");
    expect(screen.getByText("No change")).toHaveClass("text-muted-700");
    const equalRow = screen.getByLabelText(/^Uniqueness/);
    expect(within(equalRow).getAllByTitle(/^(Before|After):/)).toHaveLength(1);
  });

  it("draws both dots with titles on improved rows", () => {
    render(<QualityDimensions before={scores({ completeness: 90 })} after={scores({ completeness: 95 })} />);
    const row = screen.getByLabelText(/^Completeness/);
    expect(within(row).getByTitle("Before: 90.0")).toBeInTheDocument();
    expect(within(row).getByTitle("After: 95.0")).toBeInTheDocument();
  });

  it("says which side lacks a dimension and draws only the present dot", () => {
    render(
      <QualityDimensions
        before={scores({ completeness: 80 })}
        after={scores({ completeness: 95, validity: 100 })}
      />,
    );
    expect(screen.getByText("Not enough data before")).toBeInTheDocument();
    const row = screen.getByLabelText(/^Validity/);
    expect(within(row).getAllByTitle(/^(Before|After):/)).toHaveLength(1);
    expect(within(row).getByTitle("After: 100.0")).toBeInTheDocument();
    expect(screen.getByLabelText("Validity: before not enough data, after 100.0")).toBeInTheDocument();
  });

  it("says not enough data after when only the after side is missing", () => {
    render(<QualityDimensions before={scores({ completeness: 80, validity: 70 })} after={scores({ completeness: 95 })} />);
    expect(screen.getByText("Not enough data after")).toBeInTheDocument();
  });

  it("shows a dotless row when a dimension is absent on both sides", () => {
    render(<QualityDimensions before={scores({ completeness: 80 })} after={scores({ completeness: 95 })} />);
    const row = screen.getByLabelText("Timeliness: not enough data");
    expect(within(row).queryAllByTitle(/^(Before|After):/)).toHaveLength(0);
    expect(within(row).getByText("Not enough data")).toBeInTheDocument();
  });

  it("shows only before dots and a note when cleaning failed", () => {
    render(<QualityDimensions before={scores({ completeness: 80, validity: 90 })} after={null} />);
    expect(screen.getByText("Cleaning failed — showing original data only")).toBeInTheDocument();
    expect(screen.queryAllByTitle(/^After:/)).toHaveLength(0);
    expect(screen.getAllByTitle(/^Before:/)).toHaveLength(2);
    expect(screen.getAllByText("—").length).toBe(5);
    expect(screen.getByLabelText("Completeness: before 80.0, cleaning failed")).toBeInTheDocument();
  });

  it("shows a message when no dimension is present", () => {
    render(<QualityDimensions before={scores({})} after={scores({})} />);
    expect(screen.getByText(/Not enough data to score any quality dimension/)).toBeInTheDocument();
  });
});
