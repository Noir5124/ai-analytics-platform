import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import type { Kpi } from "../../lib/kpis";
import { KpiCard } from "./KpiCard";
import { KpiGrid } from "./KpiGrid";

const base: Kpi = {
  id: "late_rate", label: "Late rate", description: "Share of late deliveries.", unit: "percent", direction: "lower_is_better",
  formula: "share(late_flag) * 100", status: "ok", value: 12.34, columns_used: ["late_flag"], row_count: 1500,
  delta: 2.5, delta_pct: 25, sparkline: [1, 2, 3], period_labels: ["a", "b", "c"], granularity: "month",
};
const unavailable: Kpi = { ...base, id: "u", label: "Margin", status: "unavailable", value: undefined, reason: "missing cost" };

const renderCard = (kpi: Kpi) =>
  render(
    <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <KpiCard kpi={kpi} datasetId="ds1" />
    </MemoryRouter>,
  );

describe("KpiCard accent", () => {
  it("takes its category colour through Card accent, with no hover lift", () => {
    renderCard({ ...base, id: "revenue", unit: "currency" });
    const card = screen.getByRole("article", { name: "Late rate" });
    expect(card).toHaveAttribute("data-accent", card.getAttribute("data-category"));
    expect(card.className).not.toContain("card-lift");
  });
});

describe("KpiCard", () => {
  it("shows the formatted value and a coloured delta", () => {
    renderCard({ ...base, unit: "currency" });
    expect(screen.getByTestId("kpi-value")).toHaveTextContent("12.34");
    expect(screen.getByText("vs previous month")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Trend over the last 3 months" })).toBeInTheDocument();
  });

  it.each([
    ["higher_is_better", 5, "good", "text-success"],
    ["higher_is_better", -5, "bad", "text-danger"],
    ["lower_is_better", 5, "bad", "text-danger"],
    ["lower_is_better", -5, "good", "text-success"],
    ["neutral", 5, "neutral", "text-ink-2"],
    ["neutral", -5, "neutral", "text-ink-2"],
  ] as const)("%s with delta %s is %s", (direction, delta, tone, cls) => {
    renderCard({ ...base, unit: "currency", direction, delta, delta_pct: delta * 10 });
    const chip = screen.getByTestId("kpi-delta");
    expect(chip).toHaveAttribute("data-tone", tone);
    expect(chip.className).toContain(cls);
    expect(chip).toHaveTextContent(`${delta > 0 ? "▲" : "▼"}${Math.abs(delta * 10).toFixed(1)}%`);
  });

  it("shows percent-unit changes as percentage points, not a relative percent", () => {
    renderCard({ ...base, unit: "percent", delta: 12.5, delta_pct: 80 });
    const chip = screen.getByTestId("kpi-delta");
    expect(chip).toHaveTextContent("▲12.5 pts");
    expect(chip).not.toHaveTextContent("80");
  });

  it("names the two complete periods being compared", () => {
    renderCard({ ...base, unit: "currency", direction: "higher_is_better", delta: 4, delta_pct: 4.1, delta_periods: ["2024-08", "2024-09"] });
    expect(screen.getByTestId("kpi-delta")).toHaveTextContent("▲4.1% Sep vs Aug");
    expect(screen.queryByText(/vs previous/)).not.toBeInTheDocument();
  });

  it("draws the partial last point dashed and muted", () => {
    const { rerender } = renderCard({ ...base, last_point_partial: true });
    expect(screen.getByTestId("spark-solid").getAttribute("points")).toBe("3.0,37.0 60.0,20.0");
    const tail = screen.getByTestId("spark-partial");
    expect(tail.getAttribute("stroke-dasharray")).toBe("3 3");
    expect(tail.getAttribute("class")).toContain("stroke-ink-3");
    rerender(
      <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <KpiCard kpi={{ ...base, last_point_partial: false }} />
      </MemoryRouter>,
    );
    expect(screen.queryByTestId("spark-partial")).not.toBeInTheDocument();
    expect(screen.getByTestId("spark-solid")).toBeInTheDocument();
  });

  it("shows neither badge nor dashing when the partial period was omitted from the sparkline", () => {
    renderCard({ ...base, last_period_partial: true, last_point_partial: false });
    expect(screen.queryByText("partial period")).not.toBeInTheDocument();
    expect(screen.queryByTestId("spark-partial")).not.toBeInTheDocument();
    expect(screen.getByTestId("spark-solid")).toBeInTheDocument();
  });

  it("flags a partial last period", () => {
    renderCard({ ...base, last_point_partial: true });
    expect(screen.getByText("partial period")).toBeInTheDocument();
  });

  it("shows a chip instead of a delta when the latest period has too little data", () => {
    renderCard({ ...base, skipped_last_period: true });
    expect(screen.getByText("latest period has too little data")).toBeInTheDocument();
    expect(screen.queryByTestId("kpi-delta")).not.toBeInTheDocument();
  });

  it("shows target status", () => {
    renderCard({ ...base, target: 10, target_status: "off_track" });
    expect(screen.getByRole("img", { name: "Off track" })).toBeInTheDocument();
  });

  it("explains how the KPI is calculated", () => {
    renderCard(base);
    fireEvent.click(screen.getByRole("button", { name: "How Late rate is calculated" }));
    const tip = screen.getByRole("tooltip");
    expect(tip).toHaveTextContent("share(late_flag) * 100");
    expect(tip).toHaveTextContent("Columns: late_flag");
    expect(tip).toHaveTextContent("Based on 1,500 rows");
  });

  it("mentions filled-in values only when there are some", () => {
    const { unmount } = renderCard({ ...base, imputed_values: 12 });
    fireEvent.click(screen.getByRole("button", { name: "How Late rate is calculated" }));
    expect(screen.getByRole("tooltip")).toHaveTextContent("Includes up to 12 filled-in values");
    unmount();
    renderCard({ ...base, imputed_values: 0 });
    fireEvent.click(screen.getByRole("button", { name: "How Late rate is calculated" }));
    expect(screen.getByRole("tooltip")).not.toHaveTextContent("filled-in");
  });

  it("stays open when clicked while hovered, and closes on leave or Escape", () => {
    renderCard(base);
    const button = screen.getByRole("button", { name: "How Late rate is calculated" });
    const wrapper = button.parentElement as HTMLElement;
    fireEvent.mouseEnter(wrapper);
    expect(screen.getByRole("tooltip")).toBeInTheDocument();
    fireEvent.click(button);
    expect(screen.getByRole("tooltip")).toBeInTheDocument();
    fireEvent.keyDown(button, { key: "Escape" });
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
    fireEvent.click(button);
    fireEvent.mouseLeave(wrapper);
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  });

  it("shortens values from a million up and keeps the exact figure in the title and tooltip", () => {
    renderCard({ ...base, unit: "currency", value: 156_312_345.67, delta: undefined, delta_pct: undefined });
    const value = screen.getByTestId("kpi-value");
    expect(value).toHaveTextContent("156.3M");
    expect(value).toHaveAttribute("title", "156,312,345.67");
    fireEvent.click(screen.getByRole("button", { name: "How Late rate is calculated" }));
    expect(screen.getByRole("tooltip")).toHaveTextContent("Exact value: 156,312,345.67");
  });

  it("leaves smaller values exact", () => {
    renderCard({ ...base, unit: "currency", value: 999_999.5, delta: undefined, delta_pct: undefined });
    expect(screen.getByTestId("kpi-value")).toHaveTextContent("999,999.50");
    expect(screen.getByTestId("kpi-value")).not.toHaveAttribute("title");
  });

  it("never shows a value for unavailable KPIs, gives the reason, and links to role review", () => {
    renderCard(unavailable);
    expect(screen.queryByTestId("kpi-value")).not.toBeInTheDocument();
    expect(screen.getByText("missing cost")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Review roles" })).toHaveAttribute("href", "/datasets/ds1/roles");
  });

  it("offers no role link for computation failures", () => {
    renderCard({ ...unavailable, reason: "not computable: division by zero" });
    expect(screen.getByText("not computable: division by zero")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Review roles" })).not.toBeInTheDocument();
  });

  it("formats unit none as a plain number", () => {
    renderCard({ ...base, unit: "none", value: 1234.5, delta: undefined, delta_pct: undefined });
    expect(screen.getByTestId("kpi-value")).toHaveTextContent("1,234.5");
  });
});

describe("KpiCard visuals", () => {
  it("tints the trend by meaning: improving, worsening, neutral", () => {
    const first = renderCard({ ...base, direction: "lower_is_better", delta: -3 });
    expect(screen.getByTestId("sparkline")).toHaveAttribute("data-colour", "success");
    first.unmount();
    const second = renderCard({ ...base, direction: "lower_is_better", delta: 3 });
    expect(screen.getByTestId("sparkline")).toHaveAttribute("data-colour", "danger");
    second.unmount();
    renderCard({ ...base, direction: "neutral", delta: 3 });
    expect(screen.getByTestId("sparkline")).toHaveAttribute("data-colour", "primary");
  });

  it("shows a category icon chip with an accessible name", () => {
    renderCard({ ...base, formula: "sum(revenue)", unit: "currency" });
    expect(screen.getByTestId("kpi-icon")).toHaveTextContent("Money");
    expect(screen.getByRole("article", { name: "Late rate" })).toHaveAttribute("data-category", "money");
  });

  it("marks the lowest and highest complete points and shows a per-period tooltip", () => {
    renderCard({ ...base, unit: "currency", sparkline: [14_200_000, 9_000_000, 12_000_000], period_labels: ["2025-07", "2025-08", "2025-09"] });
    expect(screen.getByTestId("spark-min")).toBeInTheDocument();
    expect(screen.getByTestId("spark-max")).toBeInTheDocument();
    const spark = screen.getByTestId("sparkline");
    fireEvent.focus(spark);
    expect(screen.getByTestId("spark-tip")).toHaveTextContent("Sep 2025 · 12M");
    fireEvent.keyDown(spark, { key: "ArrowLeft" });
    fireEvent.keyDown(spark, { key: "ArrowLeft" });
    expect(screen.getByTestId("spark-tip")).toHaveTextContent("Jul 2025 · 14.2M");
  });

  it("flags the partial final point in the tooltip", () => {
    renderCard({ ...base, last_point_partial: true });
    fireEvent.focus(screen.getByTestId("sparkline"));
    expect(screen.getByTestId("spark-tip")).toHaveTextContent("(partial)");
  });

  it("compact cards skip the min/max markers", () => {
    render(
      <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <KpiCard kpi={{ ...base, sparkline: [1, 3, 2] }} variant="compact" />
      </MemoryRouter>,
    );
    expect(screen.queryByTestId("spark-min")).not.toBeInTheDocument();
    expect(screen.getByRole("article", { name: "Late rate" })).toHaveAttribute("data-variant", "compact");
  });
});

describe("KpiGrid", () => {
  it("renders the first three available KPIs as hero cards and the rest as standard", () => {
    const ks = ["a", "b", "c", "d", "e"].map((id) => ({ ...base, id, label: `K${id}` }));
    render(
      <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <KpiGrid kpis={[unavailable, ...ks]} datasetId="ds1" />
      </MemoryRouter>,
    );
    const heroes = within(screen.getByTestId("kpi-heroes")).getAllByRole("article");
    expect(heroes.map((h) => h.getAttribute("aria-label"))).toEqual(["Ka", "Kb", "Kc"]);
    expect(screen.getByRole("article", { name: "Kd" })).toHaveAttribute("data-variant", "standard");
    expect(screen.getByRole("article", { name: "Ke" })).toHaveAttribute("data-variant", "standard");
  });

  it("lists available KPIs first and collapses unavailable ones", () => {
    render(
      <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <KpiGrid kpis={[unavailable, base]} datasetId="ds1" />
      </MemoryRouter>,
    );
    expect(screen.getByRole("article", { name: "Late rate" })).toBeInTheDocument();
    expect(screen.queryByRole("article", { name: "Margin" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "1 KPI not available" }));
    expect(screen.getByRole("article", { name: "Margin" })).toBeInTheDocument();
  });
});
