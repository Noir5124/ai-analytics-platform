import { describe, expect, it } from "vitest";
import {
  buildRunOptions, confusionInsight, formatMetric, forecastInsight, getForecast, getPrediction, headline, horizonLabel, initialOptions,
  fitBanners, imbalanceNote, seasonalNote, learningCurveChart, learningCurveInsight, skewedR2Note, predictionInsights, trainScoreHeader, trainScoreText, leakageBannerText, logScaleNote, missingOption, sortLeaderboard,
} from "./predictions";
import type { ForecastPayload } from "./predictions";
import { prediction } from "./predictionFixtures";

describe("run options", () => {
  it("blocks the run until a prediction target is chosen", () => {
    expect(missingOption(["prediction"], initialOptions)).toMatch(/column to predict/);
    expect(missingOption(["prediction"], { ...initialOptions, target: "revenue" })).toBeNull();
    expect(missingOption(["forecast"], initialOptions)).toBeNull();
  });

  it("blocks what-if without prediction or KPIs", () => {
    expect(missingOption(["whatif"], initialOptions)).toMatch(/Prediction or KPIs/);
    expect(missingOption(["whatif", "kpis"], initialOptions)).toBeNull();
  });

  it("sends options only for selected features, leaving the metric out on automatic", () => {
    const state = { target: "revenue", metric: "", horizon: 6 };
    expect(buildRunOptions(["prediction", "forecast"], state)).toEqual({ prediction: { target: "revenue" }, forecast: { horizon: 6 } });
    expect(buildRunOptions(["forecast"], { ...state, metric: "cost" })).toEqual({ forecast: { horizon: 6, metric: "cost" } });
    expect(buildRunOptions(["kpis"], state)).toEqual({});
  });

  it("labels the horizon by period length", () => {
    expect(horizonLabel(3, "month")).toBe("3 months");
    expect(horizonLabel(1, "week")).toBe("1 week");
    expect(horizonLabel(2)).toBe("2 periods");
  });
});

describe("prediction wording", () => {
  it("writes the headline with the spread and the simple-guess score", () => {
    expect(headline(prediction())).toBe("Model in use: Gradient boosting · R² 0.62 (± 0.03) vs simple guess 0.00");
  });

  it("says the model in use does not beat the simple guess when the best does not beat it", () => {
    const p = prediction({
      leaderboard: [
        { model: "baseline", metrics: { r2: { mean: 0, std: 0 } } },
        { model: "linear", metrics: { r2: { mean: -0.02, std: 0.05 } } },
      ],
      best_model: "linear",
    });
    expect(headline(p)).toBe("Model in use (does not beat the simple guess): Linear model · R² -0.02 (± 0.05) vs simple guess 0.00");
  });

  it("shows three decimals from 0.995 so near-perfect is not rounded to 1.00", () => {
    expect(formatMetric("accuracy", 0.998)).toBe("0.998");
    expect(formatMetric("accuracy", 0.994)).toBe("0.99");
    expect(formatMetric("f1_macro", 1)).toBe("1.000");
  });

  it("shows large errors without decimals", () => {
    expect(formatMetric("mae", 18432.57)).toBe("18,433");
    expect(formatMetric("rmse", 12.345)).toBe("12.35");
  });

  it("orders the leaderboard best first", () => {
    expect(sortLeaderboard(prediction()).map((r) => r.model)).toEqual(["gradient_boosting", "linear", "baseline"]);
  });

  it("names the features that may leak", () => {
    const p = prediction({ suspiciously_good: true, leakage_warning: { features: ["a", "b"], reason: "r" } });
    expect(leakageBannerText(p)).toBe("Results look too good to be true — a, b may leak the answer");
    expect(leakageBannerText(prediction())).toBeNull();
  });

  it("reads a confusion matrix without inventing numbers", () => {
    const p = prediction({ confusion_matrix: { labels: ["a", "b"], counts: [[8, 2], [1, 9]] } });
    expect(confusionInsight(p)).toBe("17 of 20 unseen rows were classified correctly (85%)");
  });

  it("ignores payloads without a leaderboard", () => {
    expect(getPrediction({})).toBeNull();
    expect(getPrediction({ prediction: { status: "x" } })).toBeNull();
  });
});

describe("forecast wording", () => {
  const f = (over: Partial<ForecastPayload> = {}) =>
    ({
      metric: "revenue", metric_label: "Revenue", unit: "currency", granularity: "month", horizon: 2, seasonal: false,
      history: [{ label: "2024-11", value: 100 }, { label: "2024-12", value: 100 }],
      forecast: [
        { label: "2025-01", value: 105, lo80: 1, hi80: 2, lo95: 0, hi95: 3 },
        { label: "2025-02", value: 110, lo80: 1, hi80: 2, lo95: 0, hi95: 3 },
      ],
      holdout: { periods: 2, mae: 5 }, chart: { id: "forecast_main", type: "line", title: "t", series: [], data: [] },
      ...over,
    }) as ForecastPayload;

  it("explains the seasonal note by whether seasonal models were tried", () => {
    expect(seasonalNote(f({ seasonal: true, seasonal_considered: true }))).toMatch(/repeating seasonal pattern/);
    expect(seasonalNote(f({ seasonal: false, seasonal_considered: true })))
      .toBe("Seasonal models were tried but a non-seasonal one was more accurate.");
    expect(seasonalNote(f({ seasonal: false, seasonal_considered: false })))
      .toBe("No seasonal pattern was tried: that needs at least two full cycles of history.");
    expect(seasonalNote(f({ seasonal: false }))).toBeNull();  // results stored before the flag existed: no reason is given
  });

  it("describes the projected change against the latest period", () => {
    expect(forecastInsight(f())).toBe("Revenue is projected to rise 10% by Feb, compared with the latest period");
  });

  it("turns an unavailable forecast into its reason", () => {
    expect(getForecast({ forecast: { status: "unavailable", reason: "Needs at least 12 periods of history" } })).toEqual({
      status: "unavailable",
      reason: "Needs at least 12 periods of history",
    });
    expect(getForecast({})).toBeNull();
  });
});

describe("fit wording", () => {
  const fit = (f: "good" | "overfitting" | "overfitting_severe" | "no_signal", unstable = false) => ({ fit: f, train: 0.9, gap: 0.3, gap_reliable: true, unstable });

  it("raises a warning only for overfitting best models, and an info for instability", () => {
    expect(fitBanners(prediction({ fit_summary: fit("good") }))).toEqual([]);
    expect(fitBanners(prediction({ fit_summary: fit("no_signal") }))).toEqual([]);
    expect(fitBanners(prediction({ fit_summary: fit("overfitting") })).map((b) => b.tone)).toEqual(["warning"]);
    expect(fitBanners(prediction({ fit_summary: fit("overfitting_severe", true) })).map((b) => b.tone)).toEqual(["warning", "info"]);
    expect(fitBanners(prediction({ fit_summary: fit("good", true) })).map((b) => b.tone)).toEqual(["info"]);
    expect(fitBanners(prediction())).toEqual([]);
  });

  it("describes the headline by error improvement for number targets", () => {
    const p = prediction({ mae_improvement_vs_baseline: 0.5 });
    expect(headline(p)).toBe("Model in use: Gradient boosting · Typical error 50% lower than the simple guess (MAE 500 vs 900) · R² 0.62 (± 0.03)");
    expect(headline(prediction({ mae_improvement_vs_baseline: null }))).toBe("Model in use: Gradient boosting · R² 0.62 (± 0.03) vs simple guess 0.00");
  });

  it("writes the imbalance and log-scale notes only when they apply", () => {
    expect(imbalanceNote(prediction({ imbalanced: true, minority_share: 0.12 }))).toMatch(/Rare outcome \(12%\)/);
    expect(imbalanceNote(prediction({ imbalanced: false, minority_share: 0.4 }))).toBeNull();
    expect(logScaleNote(prediction({ target_transform: "log1p" }))).toMatch(/log scale/);
    expect(logScaleNote(prediction({ target_transform: null }))).toBeNull();
  });

  it("words the learning-curve insight from the more_data_helps flag", () => {
    const lc = { sizes: [1, 2, 3, 4], train: [1, 1, 1, 1], cv: [0, 0, 0, 0] };
    expect(learningCurveInsight({ ...lc, more_data_helps: true })).toBe("More data would likely improve this model");
    expect(learningCurveInsight({ ...lc, more_data_helps: false })).toMatch(/unlikely to help/);
  });
});

describe("explained-variance sentence", () => {
  const r2 = (mean: number) =>
    prediction({
      leaderboard: [
        { model: "baseline", metrics: { r2: { mean: 0, std: 0 } } },
        { model: "gradient_boosting", metrics: { r2: { mean, std: 0.01 } } },
      ],
    });
  it("never rounds a share up to 100%", () => {
    expect(predictionInsights(r2(0.996))[0]).toContain("explains 99.6% of the variation");
    expect(predictionInsights(r2(0.62))[0]).toContain("explains 62% of the variation");
  });
});

describe("skewed target wording", () => {
  it("only notes R2 for a skewed number target", () => {
    const lowR2 = (r2: number) =>
      prediction({
        skewed_target: true,
        leaderboard: [
          { model: "baseline", metrics: { r2: { mean: 0, std: 0 } } },
          { model: "gradient_boosting", metrics: { r2: { mean: r2, std: 0.03 } } },
        ],
      });
    expect(skewedR2Note(lowR2(0.3))).toMatch(/pulled down by a few extreme values/);
    expect(skewedR2Note(lowR2(0.499))).toMatch(/pulled down/);
    expect(skewedR2Note(lowR2(0.5))).toBeNull();
    expect(skewedR2Note(lowR2(0.996))).toBeNull(); // R² of 0.996 is not "pulled down"
    expect(skewedR2Note(prediction({ skewed_target: false }))).toBeNull();
    expect(skewedR2Note(prediction({ task: "classification", skewed_target: true }))).toBeNull();
  });

  it("reads training error from train_mae when diagnosing by error", () => {
    const p = prediction({ diagnostic_metric: "mae" });
    const row = { model: "linear", metrics: {}, train: 0.2, train_mae: 123.4 };
    expect(trainScoreHeader(p)).toBe("Error on training rows");
    expect(trainScoreText(p, row)).toBe("123.4");
    expect(trainScoreHeader(prediction())).toBe("Score on training rows");
    expect(trainScoreText(prediction(), row)).toBe("0.20");
    expect(trainScoreText(p, { model: "x", metrics: {} })).toBe("—");
  });

  it("describes an error learning curve with a lower-is-better label", () => {
    const lc = { metric: "mae" as const, sizes: [1, 2, 3, 4], train: [1, 1, 1, 1], cv: [4, 3, 2, 2], more_data_helps: false };
    expect(learningCurveChart(lc, "t").y).toBe("Typical error (lower is better)");
    expect(learningCurveChart({ ...lc, metric: "score" }, "t").y).toBeUndefined();
  });
});
