import { cloneElement } from "react";
import type { ReactElement } from "react";
import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import type { Kpi, KpisPayload } from "../../lib/kpis";
import { KpisTab } from "./KpisTab";

vi.mock("recharts", async (orig) => {
  const actual = await orig<typeof import("recharts")>();
  return { ...actual, ResponsiveContainer: ({ children }: { children: ReactElement }) => cloneElement(children, { width: 600, height: 300 } as object) };
});

const kpi = (over: Partial<Kpi>): Kpi => ({
  id: "k", label: "Revenue", description: "d", unit: "currency", direction: "higher_is_better", formula: "sum(revenue)",
  status: "ok", value: 1000, columns_used: ["revenue"], row_count: 10, ...over,
});

const renderTab = (payload: Pick<KpisPayload, "kpis" | "time_column" | "granularity"> & Partial<KpisPayload>) =>
  render(
    <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <KpisTab payload={{ excluded_dates: 0, warnings: [], ...payload }} datasetId="d1" />
    </MemoryRouter>,
  );

describe("KpisTab", () => {
  it("states the period and time column", () => {
    renderTab({ kpis: [kpi({})], time_column: "order_date", granularity: "month" });
    expect(screen.getByText(/Monthly, based on order_date/)).toBeInTheDocument();
  });

  it("reports ignored out-of-range dates only when there are some", () => {
    const { unmount } = renderTab({ kpis: [kpi({})], time_column: "d", granularity: "month", excluded_dates: 3 });
    expect(screen.getByText("3 dates outside the valid range were ignored.")).toBeInTheDocument();
    unmount();
    renderTab({ kpis: [kpi({})], time_column: "d", granularity: "month" });
    expect(screen.queryByText(/outside the valid range/)).not.toBeInTheDocument();
  });

  it("shows stage warnings as a banner", () => {
    renderTab({ kpis: [kpi({})], time_column: null, granularity: null, warnings: ["cleaning failed — computed on raw data"] });
    expect(screen.getByRole("status")).toHaveTextContent("Cleaning failed — computed on raw data");
  });

  it("says so when there is no date column", () => {
    renderTab({ kpis: [kpi({})], time_column: null, granularity: null });
    expect(screen.getByText(/No usable date column/)).toBeInTheDocument();
  });

  it("charts group breakdowns as highest-first, never 'best'", () => {
    renderTab({
      kpis: [kpi({ group: { by: "customer_segment", items: [{ label: "A", value: 5 }, { label: "B", value: 3 }] } })],
      time_column: null,
      granularity: null,
    });
    const chart = screen.getByRole("region", { name: "Revenue by customer segment" });
    expect(within(chart).getByText("Highest values first")).toBeInTheDocument();
    expect(screen.queryByText(/best/i)).not.toBeInTheDocument();
    expect(within(chart).getByTestId("donut-total")).toHaveTextContent("8.00");
    expect(within(chart).getByTestId("chart-insight")).toHaveTextContent("A brings 63% of revenue");
  });

  it("charts averages as a lollipop with the overall value as reference", () => {
    renderTab({
      kpis: [
        kpi({
          label: "Avg lead time", formula: "mean(lead_time)", unit: "none", value: 5,
          group: { by: "supplier", items: [{ label: "S1", value: 6 }, { label: "S2", value: 4 }] },
        }),
      ],
      time_column: null,
      granularity: null,
    });
    const chart = screen.getByRole("region", { name: "Avg lead time by supplier" });
    expect(within(chart).getAllByTestId("lollipop-row")).toHaveLength(2);
    expect(within(chart).getByTestId("chart-insight")).toHaveTextContent("S1 has the highest avg lead time (6), 20% above the overall value");
    expect(within(chart).getByText(/Overall 5/)).toBeInTheDocument();
  });

  it("skips breakdowns for unavailable KPIs and groups with a single item", () => {
    renderTab({
      kpis: [
        kpi({ id: "a", label: "One", group: { by: "region", items: [{ label: "A", value: 1 }] } }),
        kpi({ id: "b", label: "Two", status: "unavailable", value: undefined, reason: "missing cost", group: { by: "region", items: [{ label: "A", value: 1 }, { label: "B", value: 2 }] } }),
      ],
      time_column: null,
      granularity: null,
    });
    expect(screen.queryByText("Breakdowns")).not.toBeInTheDocument();
  });

  it("shows an empty state without KPIs", () => {
    renderTab({ kpis: [], time_column: null, granularity: null });
    expect(screen.getByText("No KPIs for this niche")).toBeInTheDocument();
  });
});
