import { render, screen } from "@testing-library/react";
import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";
import type { QualityScores } from "../../lib/results";
import { QualityDimensions } from "./QualityDimensions";

const scores = (dimensions: QualityScores["dimensions"]): QualityScores => ({
  overall: 90,
  dimensions,
  issues: [],
  row_count: 10,
  col_count: 2,
});

describe("QualityDimensions", () => {
  beforeAll(() => {
    vi.spyOn(console, "warn").mockImplementation(() => undefined); // recharts warns about 0x0 size in jsdom
    // jsdom has no ResizeObserver, which recharts' ResponsiveContainer needs
    globalThis.ResizeObserver ??= class {
      observe() {}
      unobserve() {}
      disconnect() {}
    };
  });

  it("notes dimensions with nothing to measure instead of plotting them", () => {
    render(
      <QualityDimensions
        before={scores({ completeness: 80, validity: 90 })}
        after={scores({ completeness: 95, validity: 100 })}
      />,
    );
    expect(screen.getByRole("img", { name: /by dimension/ })).toBeInTheDocument();
    expect(screen.getByText(/Not enough data to score: Uniqueness, Consistency, Timeliness/)).toBeInTheDocument();
  });

  it("shows Not enough data when no dimension is present", () => {
    render(<QualityDimensions before={scores({})} after={scores({})} />);
    expect(screen.getByText(/Not enough data to score any quality dimension/)).toBeInTheDocument();
  });

  it("notes which side lacks a dimension instead of an invisible bar", () => {
    render(
      <QualityDimensions
        before={scores({ completeness: 80 })}
        after={scores({ completeness: 95, validity: 100 })}
      />,
    );
    expect(screen.getByText("Validity — Before: not enough data.")).toBeInTheDocument();
  });

  it("shows only the before scores when cleaning failed", () => {
    render(<QualityDimensions before={scores({ completeness: 80 })} after={null} />);
    expect(screen.getByRole("img", { name: "Quality score by dimension, before cleaning" })).toBeInTheDocument();
    expect(screen.queryByText(/After: not enough data/)).not.toBeInTheDocument();
  });
  afterAll(() => vi.restoreAllMocks());
});
