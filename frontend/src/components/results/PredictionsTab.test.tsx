import { cloneElement } from "react";
import type { ReactElement } from "react";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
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

/** The charts mount only once "How we know this" is open (a chart inside a closed section has no size). */
const openHow = async () => {
  fireEvent.click(screen.getByText("How we know this"));
  await waitFor(() => expect(screen.getByTestId("how-we-know")).toHaveAttribute("open"));
  // the toggle event mounts the charts asynchronously: wait for that so later assertions do not race it
  await waitFor(() => expect(screen.getByTestId("how-we-know")).toHaveAttribute("data-charts", "mounted"));
};

describe("PredictionsTab model card", () => {
  it("leads with the plain-language headline and explains every metric", () => {
    renderTab(prediction());
    expect(screen.getByTestId("model-headline")).toHaveTextContent("Model in use: Gradient boosting · R² 0.62 (± 0.03) vs simple guess 0.00");
    expect(screen.getByText(/share of variation explained \(1 = perfect/)).toBeInTheDocument();
    expect(screen.getByText("typical error, in the target's units")).toBeInTheDocument();
    expect(screen.getByText("typical error, penalising big misses")).toBeInTheDocument();
    expect(screen.getByText("Estimate, not a guarantee")).toBeInTheDocument();
    expect(screen.queryByText(/barely beats a simple guess/)).not.toBeInTheDocument();
  });

  it("warns that a weak model should not be relied on", () => {
    renderTab(prediction({ weak_model: true }));
    expect(screen.getByRole("alert")).toHaveTextContent("Barely beats a simple guess");
  });

  it("warns about results that look too good to be true and names the inputs", () => {
    renderTab(prediction({ suspiciously_good: true, leakage_warning: { features: ["delivery_time"], reason: "Almost perfectly accurate." } }));
    expect(screen.getByRole("alert")).toHaveTextContent("Too good to be true: delivery_time may leak the answer");
  });

  it("lists models best first with the simple-guess row kept and muted", () => {
    renderTab(prediction());
    const rows = screen.getAllByTestId(/^model-row-/).map((r) => r.getAttribute("data-testid"));
    expect(rows).toEqual(["model-row-gradient_boosting", "model-row-linear", "model-row-baseline"]);
    const baseline = screen.getByTestId("model-row-baseline");
    expect(baseline).toHaveClass("text-ink-2");
    expect(within(baseline).getByText("0.00 (± 0.00)")).toBeInTheDocument();
    expect(within(screen.getByTestId("model-row-gradient_boosting")).getByText("In use")).toBeInTheDocument();
  });

  it("shows classification metrics and the confusion matrix", async () => {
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
    await openHow();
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

  it("discloses rows dropped for having no date under time validation, only when there are some", () => {
    const validation = { kind: "time" as const, reason: "r", column: "order_date" };
    const { unmount } = renderTab(prediction({ validation: { ...validation, rows_without_time: 40 } }));
    expect(screen.getByText("40 rows without an order_date were left out (time-ordered testing needs a date).")).toBeInTheDocument();
    unmount();
    renderTab(prediction({ validation: { ...validation, rows_without_time: 0 } }));
    expect(screen.queryByText(/rows without/)).not.toBeInTheDocument();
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
  it("states no seasonal reason for results stored before seasonal_considered existed", () => {
    renderTab(null, { forecast: { ...ok, seasonal: false } }, ["forecast"]);
    expect(screen.queryByText(/seasonal/i)).not.toBeInTheDocument();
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

const withFit = (over: Partial<PredictionPayload> = {}) => {
  const base = prediction();
  return prediction({
    leaderboard: [
      { ...base.leaderboard[0], train: 0, fit: null },
      { ...base.leaderboard[1], train: 0.43, gap: 0.02, fit: "good", gap_reliable: true, unstable: false },
      { ...base.leaderboard[2], train: 0.95, gap: 0.33, fit: "overfitting_severe", gap_reliable: true, unstable: true },
    ],
    fit_summary: { fit: "overfitting_severe", train: 0.95, gap: 0.33, gap_reliable: true, unstable: true },
    ...over,
  });
};

describe("PredictionsTab fit diagnostics", () => {
  it("shows training score, fit badge and an unstable chip per model", () => {
    renderTab(withFit());
    const boost = screen.getByTestId("model-row-gradient_boosting");
    expect(within(boost).getByTestId("train-gradient_boosting")).toHaveTextContent("0.95");
    const badge = within(boost).getByText("Severe overfitting");
    expect(badge).toHaveClass("text-danger");
    expect(badge).toHaveAttribute("title", expect.stringContaining("memorised noise"));
    expect(within(boost).getByText("Unstable")).toBeInTheDocument();
    expect(within(screen.getByTestId("model-row-linear")).getByText("Good fit")).toHaveClass("text-success");
    expect(within(screen.getByTestId("model-row-baseline")).queryByText(/fit/i)).not.toBeInTheDocument();
  });

  it("uses a muted badge for no signal and a warning badge for overfitting", () => {
    const base = withFit();
    const lb = [...base.leaderboard];
    lb[1] = { ...lb[1], fit: "no_signal" };
    lb[2] = { ...lb[2], fit: "overfitting", unstable: false };
    renderTab({ ...base, leaderboard: lb });
    expect(screen.getByText("No signal")).toHaveClass("text-ink-2");
    expect(screen.getByText("Overfitting")).toHaveClass("text-warning");
  });

  it("shows overfitting and unstable only as reliability reasons, never as banners", () => {
    renderTab(withFit());
    const card = screen.getByTestId("answer-card");
    expect(within(card).getByText("Severe overfitting")).toBeInTheDocument();
    expect(within(card).getByText("Scores vary between test rounds")).toBeInTheDocument();
    expect(screen.queryByText(/trust the held-out score/)).not.toBeInTheDocument();
    expect(screen.queryByText(/treat with caution/)).not.toBeInTheDocument();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("shows no fit banners for a good, stable fit", () => {
    renderTab(withFit({ fit_summary: { fit: "good", train: 0.7, gap: 0.05, gap_reliable: true, unstable: false } }));
    expect(screen.queryByText(/may be overfitting/)).not.toBeInTheDocument();
    expect(screen.queryByText(/vary a lot/)).not.toBeInTheDocument();
  });

  it("shows no fit badges for a run saved before the fit fields existed", () => {
    renderTab(prediction());
    expect(screen.queryByText("Good fit")).not.toBeInTheDocument();
  });
});

describe("PredictionsTab headline variants and notes", () => {
  it("leads a number target with the error improvement when known", () => {
    renderTab(prediction({ mae_improvement_vs_baseline: 0.444 }));
    expect(screen.getByTestId("model-headline")).toHaveTextContent(
      "Model in use: Gradient boosting · Typical error 44% lower than the simple guess (MAE 500 vs 900) · R² 0.62 (± 0.03)",
    );
  });

  it("says when the typical error is no lower than the simple guess", () => {
    renderTab(prediction({ mae_improvement_vs_baseline: 0.001 }));
    expect(screen.getByTestId("model-headline")).toHaveTextContent("Typical error no lower than the simple guess");
  });

  it("notes the log-scale training", () => {
    renderTab(prediction({ target_transform: "log1p" }));
    expect(screen.getByText("Trained on a log scale because a few very large values dominate")).toBeInTheDocument();
  });

  const classification = (over: Partial<PredictionPayload> = {}) =>
    prediction({
      task: "classification",
      primary_metric: "f1_macro",
      leaderboard: [
        { model: "baseline", metrics: { accuracy: { mean: 0.96, std: 0.01 }, f1_macro: { mean: 0.49, std: 0 }, balanced_accuracy: { mean: 0.5, std: 0 } } },
        { model: "random_forest", metrics: { accuracy: { mean: 0.9, std: 0.02 }, f1_macro: { mean: 0.62, std: 0.03 }, balanced_accuracy: { mean: 0.65, std: 0.04 } } },
      ],
      best_model: "random_forest",
      ...over,
    });

  it("shows a balanced accuracy tile and the rare-outcome note for imbalanced targets", () => {
    renderTab(classification({ imbalanced: true, minority_share: 0.043 }));
    expect(screen.getAllByText("Balanced accuracy").length).toBeGreaterThan(0);
    expect(screen.getByText("Rare outcome (4.3%) — classes were weighted so the model doesn't just predict the common case")).toBeInTheDocument();
  });

  it("has no rare-outcome note for balanced targets", () => {
    renderTab(classification({ imbalanced: false, minority_share: 0.4 }));
    expect(screen.queryByText(/Rare outcome/)).not.toBeInTheDocument();
  });
});

describe("PredictionsTab learning curve", () => {
  const curve = { sizes: [100, 300, 600, 1000], train: [0.9, 0.8, 0.75, 0.7], cv: [0.3, 0.45, 0.5, 0.58], more_data_helps: true };

  it("draws the curve with the more-data insight", async () => {
    renderTab(prediction({ learning_curve: curve }));
    await openHow();
    expect(screen.getByTestId("learning-curve-chart")).toBeInTheDocument();
    expect(screen.getByText("More data would likely improve this model")).toBeInTheDocument();
  });

  it("says more data is unlikely to help when the curve is flat", async () => {
    renderTab(prediction({ learning_curve: { ...curve, more_data_helps: false } }));
    await openHow();
    expect(screen.getByText("More data is unlikely to help — the model has learned what this data can teach")).toBeInTheDocument();
  });

  it("hides the chart and shows the reason when it was skipped", async () => {
    renderTab(prediction({ learning_curve: null, learning_curve_skipped: "Skipped for datasets above 20,000 rows to keep the run fast." }));
    await openHow();
    expect(screen.queryByTestId("learning-curve-chart")).not.toBeInTheDocument();
    expect(screen.getByText(/Learning curve: Skipped for datasets above 20,000 rows/)).toBeInTheDocument();
  });
});

describe("PredictionsTab skewed number targets", () => {
  const skewed = () => {
    const base = withFit();
    return {
      ...base,
      skewed_target: true,
      diagnostic_metric: "mae",
      leaderboard: base.leaderboard.map((r, i) => ({ ...r, train_mae: [900, 650, 320][i], cv_mae: [900, 700, 500][i] })),
      learning_curve: { metric: "mae" as const, sizes: [100, 300, 600, 1000], train: [300, 320, 330, 320], cv: [700, 600, 520, 500], more_data_helps: true },
    };
  };

  it("shows training error (MAE) instead of the training score", () => {
    renderTab(skewed());
    expect(screen.getByText("Error on training rows")).toBeInTheDocument();
    expect(screen.queryByText(/Training (score|error)/)).not.toBeInTheDocument();
    expect(within(screen.getByTestId("model-row-gradient_boosting")).getByTestId("train-gradient_boosting")).toHaveTextContent("320");
  });

  it("explains that R² is pulled down by extreme values, only when R² is low", () => {
    const low = skewed();
    renderTab({ ...low, leaderboard: low.leaderboard.map((r) => (r.model === "gradient_boosting" ? { ...r, metrics: { ...r.metrics, r2: { mean: 0.3, std: 0.05 } } } : r)) });
    expect(screen.getByTestId("r2-note")).toHaveTextContent("R² is pulled down by a few extreme values — typical error is the better guide here.");
  });

  it("labels the learning curve as a typical error where lower is better", async () => {
    renderTab(skewed());
    await openHow();
    expect(screen.getByText("Typical error (lower is better)")).toBeInTheDocument();
  });

  it("keeps the score header, no R² note and a plain curve for ordinary targets", () => {
    renderTab(withFit({ learning_curve: { sizes: [1, 2, 3, 4], train: [0.9, 0.8, 0.7, 0.7], cv: [0.3, 0.4, 0.5, 0.5], more_data_helps: false } }));
    expect(screen.getByText("Score on training rows")).toBeInTheDocument();
    expect(screen.queryByTestId("r2-note")).not.toBeInTheDocument();
    expect(screen.queryByText("Typical error (lower is better)")).not.toBeInTheDocument();
  });
});

describe("PredictionsTab skewed targets rank by typical error", () => {
  const board = (): PredictionPayload => {
    const base = prediction();
    return {
      ...base,
      diagnostic_metric: "mae",
      skewed_target: true,
      mae_improvement_vs_baseline: 0.5,
      // linear has the higher R² but the higher error: typical error decides
      leaderboard: [
        { model: "baseline", metrics: { r2: { mean: 0, std: 0 }, mae: { mean: 900, std: 20 }, rmse: { mean: 1, std: 0 } } },
        { model: "linear", metrics: { r2: { mean: 0.5, std: 0.3 }, mae: { mean: 700, std: 20 }, rmse: { mean: 1, std: 0 } } },
        { model: "gradient_boosting", metrics: { r2: { mean: 0.3, std: 0.3 }, mae: { mean: 450, std: 20 }, rmse: { mean: 1, std: 0 } } },
      ],
    };
  };

  it("lists the lowest-error model first and marks MAE as the ranking column", () => {
    renderTab(board());
    const rows = screen.getAllByTestId(/^model-row-/).map((r) => r.getAttribute("data-testid"));
    expect(rows).toEqual(["model-row-gradient_boosting", "model-row-linear", "model-row-baseline"]);
    expect(screen.getByRole("columnheader", { name: /MAE.*\(ranked by\)/ })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: /^R²$/ })).toBeInTheDocument();
  });

  it("describes the MAE-selected model in the headline, and is cautious when it is no better than the simple guess", () => {
    renderTab(board());
    expect(screen.getByTestId("model-headline")).toHaveTextContent("Model in use: Gradient boosting · Typical error 50% lower");
    renderTab({ ...board(), mae_improvement_vs_baseline: -0.1 });
    expect(screen.getAllByTestId("model-headline")[1]).toHaveTextContent("Model in use (does not beat the simple guess): Gradient boosting");
  });
});

describe("PredictionsTab business-first answer", () => {
  const answered = (over: Partial<PredictionPayload> = {}) =>
    prediction({
      target: "shipping_cost",
      leaderboard: [
        { model: "baseline", metrics: { r2: { mean: 0, std: 0 }, mae: { mean: 90, std: 2 } } },
        { model: "linear", metrics: { r2: { mean: 0.7, std: 0.02 }, mae: { mean: 40, std: 1 } }, tied: true, tuned: false },
        { model: "gradient_boosting", metrics: { r2: { mean: 0.72, std: 0.02 }, mae: { mean: 33, std: 1 } }, tied: true, tuned: true, tuning_rows: 2400 },
      ],
      best_model: "linear",
      tied_with: ["gradient_boosting"],
      interval: { level: 0.9, kind: "symmetric", q: 61, holdout_coverage: 0.89 },
      fit_summary: { fit: "good", train: 0.7, gap: 0.02, gap_reliable: true, unstable: false },
      validation: { kind: "kfold", reason: "Rows are shuffled and split into 5 rounds" },
      importance: [{ feature: "distance", share: 0.62 }, { feature: "weight", share: 0.3 }],
      ...over,
    });

  it("leads with the answer, the reliability dots and the validation sentence", () => {
    renderTab(answered());
    const card = screen.getByTestId("answer-card");
    expect(card).toHaveAttribute("data-verdict", "yes");
    expect(within(card).getByRole("heading", { name: "Can we predict shipping_cost?" })).toBeInTheDocument();
    expect(screen.getByTestId("answer-sentence")).toHaveTextContent("Yes: typically within ±40, and the real value fell within ±61 for 89% of unseen rows.");
    expect(within(card).getByRole("img", { name: "Reliability: Good (4 of 5)" })).toBeInTheDocument();
    expect(within(card).getByText("Several models scored the same")).toBeInTheDocument();
    expect(screen.getByTestId("validation-sentence")).toHaveTextContent("Rows are shuffled and split into 5 rounds");
    expect(screen.queryByTestId("time-assumption")).not.toBeInTheDocument();
  });

  it("shows driver sentences below the answer", () => {
    renderTab(answered());
    const list = screen.getByRole("list", { name: "Main drivers" });
    expect(within(list).getByText(/distance is the biggest factor \(62%\)/)).toBeInTheDocument();
    expect(within(list).getByText(/weight is the next biggest \(30%\)/)).toBeInTheDocument();
  });

  it("renders the verdict sentence as plain text, not inside a badge or banner", () => {
    renderTab(answered());
    const sentence = screen.getByTestId("answer-sentence");
    expect(sentence.tagName).toBe("P");
    expect(sentence.closest("[role=alert]")).toBeNull();
    expect(sentence.parentElement).toBe(screen.getByTestId("answer-card"));
  });

  it("shows no uppercase verdict tag", () => {
    renderTab(answered({ fit_summary: { fit: "good", train: 0.7, gap: 0.02, gap_reliable: true, unstable: true } }));
    expect(screen.queryByText(/use with caution/i)).not.toBeInTheDocument();
    expect(screen.getByTestId("answer-card").querySelector(".uppercase")).toBeNull();
  });

  it("keeps the evidence in a collapsed section, with tied, tuned and GPU-only markers", () => {
    renderTab(
      answered({
        skipped_models: [{ model: "tabicl", reason: "GPU not available" }],
        engine: { gpu: false, device: null },
        model_in_use_note: "TabICL scored best but needs the GPU backend; results below describe the linear model, the best model this computer can run.",
      }),
    );
    const how = screen.getByTestId("how-we-know");
    expect(how).not.toHaveAttribute("open");
    expect(within(how).getByText("How we know this")).toBeInTheDocument();
    expect(within(screen.getByTestId("model-row-linear")).getByText("Tied")).toBeInTheDocument();
    expect(within(screen.getByTestId("model-row-gradient_boosting")).getByText("Tuned")).toBeInTheDocument();
    expect(within(screen.getByTestId("model-row-linear")).queryByText("Tuned")).not.toBeInTheDocument();
    expect(screen.getByTestId("skipped-tabicl")).toHaveTextContent("Deep-learning model skipped — no GPU available");
    expect(screen.getByTestId("engine-note")).toHaveTextContent("CPU");
    expect(screen.getByTestId("tie-note")).toHaveTextContent(/Gradient boosting scored 0.02 higher on R².*so the simpler Linear model is used/);
    expect(screen.getByTestId("range-check")).toHaveTextContent("89% of rows the model never saw");
    expect(screen.getByTestId("model-in-use-note")).toHaveTextContent("TabICL scored best but needs the GPU backend");
  });

  it("mounts the charts only when the evidence section is open", async () => {
    const importance = {
      id: "prediction_importance", type: "bar", title: "What drives shipping_cost", x: "feature", series: [{ key: "value", label: "Share" }], unit: "percent",
      data: [{ feature: "distance", value: 60 }, { feature: "weight", value: 25 }, { feature: "region", value: 15 }],
    };
    renderTab(answered({ charts: [importance] }));
    expect(screen.queryByRole("region", { name: "What drives shipping_cost" })).not.toBeInTheDocument();
    await openHow();
    expect(await screen.findByRole("region", { name: "What drives shipping_cost" })).toBeInTheDocument();
  });

  it("marks a GPU-only row and the top scorer when the model in use differs", () => {
    const base = answered();
    renderTab({
      ...base,
      best_scoring_model: "tabicl",
      leaderboard: [...base.leaderboard, { model: "tabicl", metrics: { r2: { mean: 0.9, std: 0.01 }, mae: { mean: 20, std: 1 } }, requires_gpu: true }],
    });
    const row = screen.getByTestId("model-row-tabicl");
    expect(within(row).getByText("Needs GPU")).toBeInTheDocument();
    expect(within(row).getByText("Top score")).toBeInTheDocument();
  });

  it("says the answer assumes the future looks like the past on time-validated runs", () => {
    renderTab(answered({ validation: { kind: "time", column: "order_date", reason: "Rows are ordered by order_date, so models are tested on later periods than they learn from" } }));
    expect(screen.getByTestId("time-assumption")).toHaveTextContent("Assumes future data behaves like the past");
  });

  it("answers no for a weak model, with a danger banner", () => {
    renderTab(answered({ weak_model: true }));
    expect(screen.getByTestId("answer-card")).toHaveAttribute("data-verdict", "no");
    expect(screen.getByTestId("answer-sentence")).toHaveTextContent(/^Not reliably: typical error is barely better than a simple guess/);
    expect(screen.getAllByRole("alert")).toHaveLength(1);
    expect(screen.getByRole("alert")).toHaveTextContent("Barely beats a simple guess");
  });

  it("folds a weak model that also looks too good into a single alert", () => {
    renderTab(answered({ weak_model: true, suspiciously_good: true, leakage_warning: { features: ["delivery_time"], reason: "x" } }));
    expect(screen.getAllByRole("alert")).toHaveLength(1);
    expect(screen.getByRole("alert")).toHaveTextContent(/Barely beats a simple guess.*Too good to be true/);
  });

  it("answers with caution when the scores are unstable", () => {
    renderTab(answered({ fit_summary: { fit: "good", train: 0.7, gap: 0.02, gap_reliable: true, unstable: true } }));
    expect(screen.getByTestId("answer-card")).toHaveAttribute("data-verdict", "caution");
    expect(screen.getByRole("img", { name: /Reliability: Fair \(3 of 5\)/ })).toBeInTheDocument();
  });

  it("states accuracy for a class target", () => {
    renderTab(
      prediction({
        task: "classification", target: "late_delivery", primary_metric: "f1_macro",
        leaderboard: [
          { model: "baseline", metrics: { accuracy: { mean: 0.6, std: 0.01 }, f1_macro: { mean: 0.37, std: 0.01 } } },
          { model: "random_forest", metrics: { accuracy: { mean: 0.85, std: 0.02 }, f1_macro: { mean: 0.78, std: 0.02 } } },
        ],
        best_model: "random_forest",
        prediction_set: { level: 0.9, threshold: 0.7, holdout_coverage: 0.91, avg_set_size: 1.3 },
      }),
    );
    expect(screen.getByTestId("answer-sentence")).toHaveTextContent("Yes: counting every outcome equally it scores 78% (Macro F1) against 37% for a simple guess");
    expect(screen.getByTestId("range-check")).toHaveTextContent("The shortlist held the true value on 91%");
  });

  it("names the forecast method and what the others scored", () => {
    const chart = { id: "forecast_main", type: "line", title: "Revenue: forecast", x: "x", series: [], data: [{ x: "2025-01", history: 10 }], annotations: [] };
    renderTab(
      null,
      {
        forecast: {
          status: "ok", metric: "revenue", metric_label: "Revenue", unit: "currency", granularity: "month", horizon: 1, seasonal: false,
          history: [{ label: "2025-02", value: 12 }], forecast: [{ label: "2025-03", value: 13, lo80: 11, hi80: 15, lo95: 10, hi95: 16 }],
          holdout: { periods: 3, mae: 1.5 }, chart, model_selected: "theta", holdout_note: "Model chosen as the best of 3 on the last 3 periods",
          candidates: [{ model: "ets", holdout_mae: 2.5 }, { model: "theta", holdout_mae: 1.5 }, { model: "arima", holdout_mae: 3 }],
        },
      },
      ["forecast"],
    );
    expect(screen.getByText("Method: Theta. Model chosen as the best of 3 on the last 3 periods.")).toBeInTheDocument();
    expect(screen.getByText("Typical error on those periods, by method: Theta 1.50, Exponential smoothing 2.50, ARIMA 3.00.")).toBeInTheDocument();
  });
});
