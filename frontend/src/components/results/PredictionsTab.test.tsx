import { cloneElement } from "react";
import type { ReactElement } from "react";
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { prediction } from "../../lib/predictionFixtures";
import type { PredictionPayload } from "../../lib/predictions";
import { ForecastChart } from "./ForecastChart";
import { PredictionsTab } from "./PredictionsTab";

vi.mock("recharts", async (orig) => {
  const actual = await orig<typeof import("recharts")>();
  return { ...actual, ResponsiveContainer: ({ children }: { children: ReactElement }) => cloneElement(children, { width: 600, height: 300 } as object) };
});

const renderTab = (p: PredictionPayload | null, extra: Record<string, unknown> = {}, features?: string[]) =>
  render(<PredictionsTab results={{ ...(p ? { prediction: p } : {}), ...extra }} features={features} />);

describe("PredictionsTab model card", () => {
  it("leads with the plain-language headline and explains every metric", () => {
    renderTab(prediction());
    expect(screen.getByTestId("model-headline")).toHaveTextContent("Best model: Gradient boosting · R² 0.62 (± 0.03) vs simple guess 0.00");
    expect(screen.getByText(/share of variation explained \(1 = perfect/)).toBeInTheDocument();
    expect(screen.getByText("typical error, in the target's units")).toBeInTheDocument();
    expect(screen.getByText("typical error, penalising big misses")).toBeInTheDocument();
    expect(screen.getByText("Estimate, not a guarantee")).toBeInTheDocument();
    expect(screen.queryByText(/barely beats a simple guess/)).not.toBeInTheDocument();
  });

  it("warns that a weak model should not be relied on", () => {
    renderTab(prediction({ weak_model: true }));
    expect(screen.getByRole("alert")).toHaveTextContent("This model barely beats a simple guess — don't rely on it");
  });

  it("warns about results that look too good to be true and names the inputs", () => {
    renderTab(prediction({ suspiciously_good: true, leakage_warning: { features: ["delivery_time"], reason: "Almost perfectly accurate." } }));
    expect(screen.getByRole("alert")).toHaveTextContent("Results look too good to be true — delivery_time may leak the answer");
  });

  it("lists models best first with the simple-guess row kept and muted", () => {
    renderTab(prediction());
    const rows = screen.getAllByTestId(/^model-row-/).map((r) => r.getAttribute("data-testid"));
    expect(rows).toEqual(["model-row-gradient_boosting", "model-row-linear", "model-row-baseline"]);
    const baseline = screen.getByTestId("model-row-baseline");
    expect(baseline).toHaveClass("text-muted-700");
    expect(within(baseline).getByText("0.00 (± 0.00)")).toBeInTheDocument();
    expect(within(screen.getByTestId("model-row-gradient_boosting")).getByText("Best")).toBeInTheDocument();
  });

  it("shows classification metrics and the confusion matrix", () => {
    const p = prediction({
      task: "classification",
      primary_metric: "f1_macro",
      leaderboard: [
        { model: "baseline", metrics: { accuracy: { mean: 0.6, std: 0.01 }, f1_macro: { mean: 0.37, std: 0.01 } } },
        { model: "random_forest", metrics: { accuracy: { mean: 0.8, std: 0.02 }, f1_macro: { mean: 0.78, std: 0.02 } } },
      ],
      best_model: "random_forest",
      confusion_matrix: { labels: ["no", "yes"], counts: [[40, 10], [5, 45]] },
      charts: [{ id: "prediction_confusion", type: "heatmap", title: "Predicted vs actual late", series: [], data: [{ x: "Predicted no", y: "Actual no", value: 40 }] }],
    });
    renderTab(p);
    expect(screen.getByTestId("model-headline")).toHaveTextContent("Macro F1 0.78 (± 0.02) vs simple guess 0.37");
    expect(screen.getByRole("img", { name: "Predicted vs actual late" })).toBeInTheDocument();
    expect(screen.getByText("85 of 100 unseen rows were classified correctly (85%)")).toBeInTheDocument();
  });

  it("lists the columns that were not used, with reasons", () => {
    renderTab(prediction({ excluded_features: [{ column: "order_id", reason: "identifier" }, { column: "delay_days", reason: "derived from the target" }] }));
    const list = screen.getByRole("list", { name: "Columns not used" });
    expect(within(list).getByText("order_id")).toBeInTheDocument();
    expect(within(list).getByText("derived from the target")).toBeInTheDocument();
  });

  it("groups the columns added by cleaning into one collapsible row", () => {
    renderTab(prediction({ excluded_features: [
      { column: "order_id", reason: "identifier" },
      { column: "is_outlier_price", reason: "added by cleaning" },
      { column: "price_was_missing", reason: "added by cleaning" },
    ] }));
    const list = screen.getByRole("list", { name: "Columns not used" });
    expect(within(list).getByText("Added by cleaning (2)")).toBeInTheDocument();
    expect(within(list).getByText("is_outlier_price")).toBeInTheDocument();
    expect(within(list).getByText("price_was_missing")).toBeInTheDocument();
    expect(within(list).getAllByText("order_id")).toHaveLength(1);
  });

  it("notes rows used, sampling and dropped imputed targets", () => {
    renderTab(prediction({ sample_capped: true, rows_dropped_imputed: 12 }));
    expect(screen.getByText(/Trained on 1,200 rows \(a random sample/)).toBeInTheDocument();
    expect(screen.getByText(/12 rows were left out because their revenue value was missing/)).toBeInTheDocument();
  });

  it("says so when the prediction step produced no model", () => {
    renderTab(null, {}, ["prediction"]);
    expect(screen.getByText("Prediction not available")).toBeInTheDocument();
  });
});

const chart = {
  id: "forecast_main", type: "line", title: "Revenue: forecast", x: "x", unit: "currency", series: [{ key: "history", label: "History" }, { key: "forecast", label: "Forecast" }],
  data: [
    { x: "2025-01", history: 10 },
    { x: "2025-02", history: 12, forecast: 12, lo80: 12, hi80: 12, lo95: 12, hi95: 12 },
    { x: "2025-03", forecast: 13, lo80: 11, hi80: 15, lo95: 10, hi95: 16 },
  ],
  annotations: [
    { type: "forecast_start", label: "2025-03" },
    { type: "forecast_band", level: 80, lower: "lo80", upper: "hi80" },
    { type: "forecast_band", level: 95, lower: "lo95", upper: "hi95" },
  ],
};

describe("ForecastChart", () => {
  it("draws both bands, the solid history, the dashed forecast and the start marker", () => {
    const { container } = render(<ForecastChart spec={chart} />);
    expect(container.querySelectorAll(".recharts-area")).toHaveLength(2);
    expect(container.querySelectorAll(".recharts-line")).toHaveLength(2);
    const dashed = [...container.querySelectorAll(".recharts-line-curve")].map((l) => l.getAttribute("stroke-dasharray"));
    expect(dashed.filter(Boolean)).toHaveLength(1);
    expect(container.querySelector(".recharts-reference-line")).toBeInTheDocument();
    expect(screen.getByText("80% range")).toBeInTheDocument();
    expect(screen.getByText("95% range")).toBeInTheDocument();
  });
});

describe("PredictionsTab forecast", () => {
  const ok = {
    status: "ok", metric: "revenue", metric_label: "Revenue", unit: "currency", granularity: "month", horizon: 1, seasonal: true,
    history: [{ label: "2025-02", value: 12 }], forecast: [{ label: "2025-03", value: 13, lo80: 11, hi80: 15, lo95: 10, hi95: 16 }],
    holdout: { periods: 3, mae: 1.5, mape: 12 }, chart, partial_period_excluded: true,
  };

  it("shows the chart, the holdout error and the notes", () => {
    renderTab(null, { forecast: ok }, ["forecast"]);
    expect(screen.getByTestId("forecast-chart")).toBeInTheDocument();
    expect(screen.getByText(/Typical error on recent periods: 1\.50 \(12%\)/)).toBeInTheDocument();
    expect(screen.getByText(/seasonal pattern found/)).toBeInTheDocument();
    expect(screen.getByText(/latest period is incomplete/)).toBeInTheDocument();
  });

  it("shows a large holdout error without decimals", () => {
    renderTab(null, { forecast: { ...ok, holdout: { periods: 3, mae: 123456.78 } } }, ["forecast"]);
    expect(screen.getByText(/Typical error on recent periods: 123,457,/)).toBeInTheDocument();
  });

  it("shows the reason instead of a line when the forecast is unavailable", () => {
    renderTab(null, { forecast: { status: "unavailable", reason: "Needs at least 12 periods of history" } }, ["forecast"]);
    expect(screen.getByText("No forecast for this run")).toBeInTheDocument();
    expect(screen.getByText("Needs at least 12 periods of history")).toBeInTheDocument();
    expect(screen.queryByTestId("forecast-chart")).not.toBeInTheDocument();
  });
});
