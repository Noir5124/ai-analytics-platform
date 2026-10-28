import type { PredictionPayload } from "./predictions";

/** Shared by tests only. */
export const prediction = (over: Partial<PredictionPayload> = {}): PredictionPayload => ({
  task: "regression",
  target: "revenue",
  primary_metric: "r2",
  leaderboard: [
    { model: "baseline", metrics: { r2: { mean: 0, std: 0 }, mae: { mean: 900, std: 20 }, rmse: { mean: 1200, std: 30 } } },
    { model: "linear", metrics: { r2: { mean: 0.41, std: 0.04 }, mae: { mean: 700, std: 20 }, rmse: { mean: 950, std: 30 } } },
    { model: "gradient_boosting", metrics: { r2: { mean: 0.62, std: 0.03 }, mae: { mean: 500, std: 15 }, rmse: { mean: 700, std: 25 } } },
  ],
  best_model: "gradient_boosting",
  baseline_model: "baseline",
  weak_model: false,
  suspiciously_good: false,
  leakage_warning: null,
  importance: [{ feature: "region", share: 0.6 }, { feature: "channel", share: 0.4 }],
  excluded_features: [],
  charts: [],
  rows_used: 1200,
  sample_capped: false,
  ...over,
});
