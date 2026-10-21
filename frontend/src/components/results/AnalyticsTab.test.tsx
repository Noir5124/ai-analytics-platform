import { cloneElement } from "react";
import type { ReactElement } from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { ChartSpec } from "../../lib/charts";
import { AnalyticsTab } from "./AnalyticsTab";

vi.mock("recharts", async (orig) => {
  const actual = await orig<typeof import("recharts")>();
  return { ...actual, ResponsiveContainer: ({ children }: { children: ReactElement }) => cloneElement(children, { width: 600, height: 300 } as object) };
});

const bar = (id: string, title: string): ChartSpec => ({
  id, type: "hbar", title, series: [{ key: "value", label: "Value" }], data: [{ label: "A", value: 2 }, { label: "B", value: 1 }],
});

describe("AnalyticsTab", () => {
  it("renders a section per feature with charts and hides empty or missing ones", () => {
    render(
      <AnalyticsTab
        results={{
          segments: { charts: [bar("s1", "Revenue by region")], summary: { measure: "revenue", aggregation: "sum" } },
          trends: { charts: [], summary: { time_column: null, reason: "no usable date column" } },
          top_bottom: { charts: [bar("t1", "Top region by revenue")], summary: { measure: "revenue", aggregation: "sum" } },
        }}
      />,
    );
    expect(screen.getByRole("heading", { name: "Segments" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Top & bottom" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Trends" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Correlations" })).not.toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Revenue by region" })).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Analytics sections" });
    expect(nav).toHaveTextContent("Segments");
    expect(nav).not.toHaveTextContent("Trends");
  });

  it("summarises the strongest correlations from the computed summary", () => {
    render(
      <AnalyticsTab
        results={{ correlations: { charts: [bar("c", "Corr")], summary: { pairs: [{ x: "price", y: "revenue", r: 0.82, n: 100 }] } } }}
      />,
    );
    expect(screen.getByText("Strongest relationships: price and revenue (r = 0.82).")).toBeInTheDocument();
  });

  it("describes the trend period and incomplete edges", () => {
    render(
      <AnalyticsTab
        results={{
          trends: {
            charts: [bar("tr", "Revenue over time")],
            summary: { time_column: "order_date", granularity: "month", last_period: "2024-06", last_period_partial: true, last_point_partial: true, truncated: false },
          },
        }}
      />,
    );
    expect(screen.getByText("Monthly, based on order_date.")).toBeInTheDocument();
    expect(screen.getByText("The last period (2024-06) is incomplete.")).toBeInTheDocument();
  });

  it("shows stage warnings once, and ignored dates under trends", () => {
    const warnings = ["cleaning failed — computed on raw data"];
    render(
      <AnalyticsTab
        results={{
          segments: { charts: [bar("s1", "Revenue by region")], summary: {}, warnings },
          trends: { charts: [bar("tr", "Revenue over time")], summary: { time_column: "d", granularity: "month", excluded_dates: 2 }, warnings },
        }}
      />,
    );
    expect(screen.getAllByText("Cleaning failed — computed on raw data")).toHaveLength(1);
    expect(screen.getByText("2 dates outside the valid range were ignored.")).toBeInTheDocument();
  });

  it("shows the first four distribution charts and offers the rest", () => {
    const charts = Array.from({ length: 7 }, (_, i) => bar(`d${i}`, `Chart ${i + 1}`));
    const seg = charts.map((c) => ({ ...c, id: `s${c.id}`, title: `Seg ${c.title}` }));
    render(<AnalyticsTab results={{ distributions: { charts, summary: {} }, segments: { charts: seg, summary: {} } }} />);
    expect(screen.getByRole("region", { name: "Chart 4" })).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Chart 5" })).not.toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Seg Chart 7" })).toBeInTheDocument(); // other sections are not capped
    fireEvent.click(screen.getByRole("button", { name: "Show 3 more" }));
    expect(screen.getByRole("region", { name: "Chart 7" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Show \d+ more/ })).not.toBeInTheDocument();
  });

  it("shows an empty state when nothing is chartable", () => {
    render(<AnalyticsTab results={{ trends: { charts: [], summary: {} } }} />);
    expect(screen.getByText("No charts to show")).toBeInTheDocument();
  });
});
