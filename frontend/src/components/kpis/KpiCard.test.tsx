import { fireEvent, render, screen } from "@testing-library/react";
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

describe("KpiCard", () => {
  it("shows the formatted value and a coloured delta", () => {
    renderCard(base);
    expect(screen.getByTestId("kpi-value")).toHaveTextContent("12.3%");
    expect(screen.getByText("vs previous month")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Trend over the last 3 months" })).toBeInTheDocument();
  });

  it.each([
    ["higher_is_better", 5, "good", "text-success"],
    ["higher_is_better", -5, "bad", "text-danger"],
    ["lower_is_better", 5, "bad", "text-danger"],
    ["lower_is_better", -5, "good", "text-success"],
    ["neutral", 5, "neutral", "text-muted-700"],
    ["neutral", -5, "neutral", "text-muted-700"],
  ] as const)("%s with delta %s is %s", (direction, delta, tone, cls) => {
    renderCard({ ...base, direction, delta, delta_pct: delta * 10 });
    const chip = screen.getByTestId("kpi-delta");
    expect(chip).toHaveAttribute("data-tone", tone);
    expect(chip.className).toContain(cls);
    expect(chip).toHaveTextContent(`${delta > 0 ? "▲" : "▼"}${Math.abs(delta * 10).toFixed(1)}%`);
  });

  it("flags a partial last period", () => {
    renderCard({ ...base, last_period_partial: true });
    expect(screen.getByText("partial period")).toBeInTheDocument();
  });

  it("shows a chip instead of a delta when the latest period has no data", () => {
    renderCard({ ...base, skipped_last_period: true });
    expect(screen.getByText("latest period has no data")).toBeInTheDocument();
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

describe("KpiGrid", () => {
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
