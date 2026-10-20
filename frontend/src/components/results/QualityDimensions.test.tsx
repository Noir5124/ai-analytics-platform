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
  afterAll(() => vi.restoreAllMocks());
});
