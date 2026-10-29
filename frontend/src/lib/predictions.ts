import { apiFetch } from "./api";
import type { ChartSpec } from "./charts";
import { formatValue, formatWhole } from "./format";
import { pctText } from "./insights";
import { periodName } from "./kpis";

// ---- Run options (what the user chooses on the Analyze page) -------------------------------------------------

export type PredictionTask = "regression" | "classification";

export interface TargetSuggestion {
  column: string;
  task: PredictionTask;
  role: string | null;
  reason: string;
}

export interface RunOptions {
  prediction?: { target: string };
  forecast?: { metric?: string; horizon: number };
}

export const getTargets = (datasetId: string) => apiFetch<TargetSuggestion[]>(`/api/datasets/${datasetId}/targets`);

export interface ForecastMetrics {
  metrics: { value: string; label: string }[];
  /** Period length the forecast would use (week / month / quarter), null when the dataset has no usable date. */
  granularity: string | null;
}

/** KPIs and additive columns a forecast can be run on, from the dataset's effective (override-aware) columns. */
export const getForecastMetrics = (datasetId: string) => apiFetch<ForecastMetrics>(`/api/datasets/${datasetId}/forecast-metrics`);

/** Roles that are a business outcome for some niche: the backend ranks these first, so they are "Recommended". */
export const RECOMMENDED_TARGET_ROLES: readonly string[] = [
  "revenue", "profit", "delivery_time", "late_flag", "churn_flag", "attrition_flag", "stockout_flag",
  "return_flag", "readmitted_flag", "satisfaction", "rating", "length_of_stay", "conversions", "quantity", "cost",
];

export const isRecommendedTarget = (t: TargetSuggestion): boolean => t.role !== null && RECOMMENDED_TARGET_ROLES.includes(t.role);

export const taskLabel = (task: PredictionTask): string => (task === "regression" ? "Predict a number" : "Predict a category");

export const MIN_HORIZON = 1;
export const MAX_HORIZON = 12;
export const DEFAULT_HORIZON = 3;

const UNIT_WORD: Record<string, [string, string]> = { week: ["week", "weeks"], month: ["month", "months"], quarter: ["quarter", "quarters"] };

/** "3 months"; before a run the period length is not known yet, so it says "periods". */
export function horizonLabel(n: number, granularity?: string | null): string {
  const [one, many] = (granularity && UNIT_WORD[granularity]) || ["period", "periods"];
  return `${n} ${n === 1 ? one : many}`;
}

// ---- Prediction results --------------------------------------------------------------------------------------

export interface MetricStat {
  mean: number;
  std: number;
}

export type FitLabel = "good" | "overfitting" | "overfitting_severe" | "no_signal";

export interface LeaderboardRow {
  model: string;
  metrics: Record<string, MetricStat>;
  /** Mean primary score on the data each model learned from (older runs do not have the fit fields). */
  train?: number;
  gap?: number;
  fit?: FitLabel | null;
  gap_reliable?: boolean;
  unstable?: boolean;
  /** Typical error on the rows the model learned from / on unseen rows (set for number targets). */
  train_mae?: number;
  cv_mae?: number;
  /** Scored within noise of the best real model (the simplest of the tied models is the one recommended). */
  tied?: boolean;
  /** The deep-learning (TabICL) row: it can only run on the GPU backend. */
  requires_gpu?: boolean;
  tuned?: boolean;
  tuning_note?: string | null;
  tuning_rows?: number | null;
}

export interface LearningCurve {
  /** "mae": train/cv are typical errors (lower is better); otherwise scores (higher is better). */
  metric?: "mae" | "score";
  sizes: number[];
  train: number[];
  cv: number[];
  more_data_helps: boolean;
}

export interface ExcludedFeature {
  column: string;
  reason: string;
  score?: number;
}

export interface ImportanceItem {
  feature: string;
  share: number;
  /** Only when the payload says which way the input pushes the target (partial dependence); never inferred here. */
  direction?: "up" | "down";
}

export type ValidationKind = "time" | "group" | "stratified" | "kfold";

export interface ValidationInfo {
  kind: ValidationKind;
  column?: string;
  /** Plain-language reason the backend chose this way of testing models. */
  reason: string;
  rows_without_time?: number;
}

/** The 90% range for number targets. `q` is the half-width ("symmetric") or the log-scale half-width ("log"). */
export interface IntervalInfo {
  level: number;
  kind: "symmetric" | "log";
  q: number;
  holdout_coverage?: number;
  holdout_avg_width?: number;
  /** A worked example: a typical (median held-out) estimate and the range around it. Absent in older results. */
  example_estimate?: number;
  example_low?: number;
  example_high?: number;
}

/** The shortlist of likely outcomes for class targets. */
export interface PredictionSetInfo {
  level: number;
  threshold: number;
  holdout_coverage?: number;
  avg_set_size?: number;
}

export interface SkippedModel {
  model: string;
  reason: string;
}

export interface PredictionPayload {
  task: PredictionTask;
  target: string;
  primary_metric: string;
  leaderboard: LeaderboardRow[];
  best_model: string;
  baseline_model: string;
  weak_model: boolean;
  suspiciously_good: boolean;
  leakage_warning: { features: string[]; reason: string } | null;
  importance: ImportanceItem[];
  excluded_features: ExcludedFeature[];
  charts: ChartSpec[];
  rows_used: number;
  rows_dropped_imputed?: number;
  sample_capped: boolean;
  fit_summary?: { fit: FitLabel | null; train: number; gap: number; gap_reliable: boolean; unstable: boolean };
  /** "mae" when the fit diagnostics use typical error (skewed number targets), else the primary metric. */
  diagnostic_metric?: string;
  learning_curve?: LearningCurve | null;
  learning_curve_skipped?: string | null;
  imbalanced?: boolean;
  minority_share?: number | null;
  skewed_target?: boolean;
  target_transform?: "log1p" | null;
  /** Fraction (0..1): how much lower the best model's typical error is than the simple guess's. */
  mae_improvement_vs_baseline?: number | null;
  confusion_matrix?: { labels: (string | number)[]; counts: number[][] };
  validation?: ValidationInfo;
  tied_with?: string[];
  /** The model whose results are described (the best one this computer can run) and the top scorer overall. */
  model_in_use?: string;
  best_scoring_model?: string;
  model_in_use_note?: string | null;
  skipped_models?: SkippedModel[];
  engine?: { gpu: boolean; device: string | null };
  interval?: IntervalInfo | null;
  prediction_set?: PredictionSetInfo | null;
  range_unavailable_reason?: string | null;
}

export interface ForecastPoint {
  label: string;
  value: number;
  lo80: number;
  hi80: number;
  lo95: number;
  hi95: number;
}

export interface ForecastPayload {
  metric: string;
  metric_label: string;
  unit: string;
  granularity: string;
  horizon: number;
  history: { label: string; value: number }[];
  forecast: ForecastPoint[];
  seasonal: boolean;
  /** Seasonal methods were among the candidates (enough history); absent in results stored before this field. */
  seasonal_considered?: boolean;
  holdout: { periods: number; mae: number; mape?: number };
  interpolated_periods?: string[];
  partial_period_excluded?: boolean;
  /** The method that scored best on the last periods, the methods tried and a plain note on how it was chosen. */
  model_selected?: string;
  candidates?: { model: string; holdout_mae: number }[];
  holdout_note?: string;
  /** Older runs name the chosen method here. */
  model?: string;
  chart: ChartSpec;
}

export type ForecastResult = { status: "unavailable"; reason: string } | ({ status: "ok" } & ForecastPayload);

export function getPrediction(results: Record<string, unknown> | undefined): PredictionPayload | null {
  const p = results?.prediction as Partial<PredictionPayload> | undefined;
  if (!p || !Array.isArray(p.leaderboard) || p.leaderboard.length === 0 || typeof p.best_model !== "string") return null;
  return {
    ...(p as PredictionPayload),
    importance: p.importance ?? [],
    excluded_features: p.excluded_features ?? [],
    charts: p.charts ?? [],
    leakage_warning: p.leakage_warning ?? null,
  };
}

export function getForecast(results: Record<string, unknown> | undefined): ForecastResult | null {
  const f = results?.forecast as (Partial<ForecastPayload> & { status?: string; reason?: string }) | undefined;
  if (!f) return null;
  if (f.status === "unavailable" || !Array.isArray(f.forecast) || !Array.isArray(f.history) || f.forecast.length === 0) {
    return { status: "unavailable", reason: f.reason ?? "The forecast could not be computed." };
  }
  return { ...(f as ForecastPayload), status: "ok" };
}

// ---- Wording -------------------------------------------------------------------------------------------------

export const MODEL_LABEL: Record<string, string> = {
  baseline: "Simple guess",
  linear: "Linear model",
  random_forest: "Random forest",
  gradient_boosting: "Gradient boosting",
  catboost: "CatBoost",
  tabicl: "TabICL (deep learning)",
  ets: "Exponential smoothing",
  arima: "ARIMA",
  theta: "Theta",
  seasonal_ets: "Seasonal exponential smoothing",
  seasonal_arima: "Seasonal ARIMA",
  seasonal_theta: "Seasonal Theta",
};
export const modelLabel = (id: string): string => MODEL_LABEL[id] ?? id.replace(/_/g, " ");

export const METRIC_NAME: Record<string, string> = {
  r2: "R²", mae: "MAE", rmse: "RMSE", accuracy: "Accuracy", f1_macro: "Macro F1", balanced_accuracy: "Balanced accuracy", roc_auc: "ROC-AUC",
};
export const METRIC_HELP: Record<string, string> = {
  r2: "share of variation explained (1 = perfect, 0 = no better than the average)",
  mae: "typical error, in the target's units",
  rmse: "typical error, penalising big misses",
  accuracy: "share of unseen rows classified correctly",
  f1_macro: "balance across classes",
  balanced_accuracy: "accuracy averaged over each outcome, so a rare outcome counts as much as a common one",
  roc_auc: "ranking quality (0.5 = random)",
};
export const metricName = (key: string): string => METRIC_NAME[key] ?? key;

/** Metric columns shown for each task, in display order (ROC-AUC only appears for two-class targets). */
export const METRICS_BY_TASK: Record<PredictionTask, string[]> = {
  regression: ["r2", "mae", "rmse"],
  classification: ["accuracy", "f1_macro", "balanced_accuracy", "roc_auc"],
};

export const metricsFor = (p: PredictionPayload): string[] => METRICS_BY_TASK[p.task].filter((k) => p.leaderboard.some((r) => k in r.metrics));

/** "0.62" for scores (three decimals from 0.995, so near-perfect is not shown as 1.00), plain numbers for errors
 *  (which are in the target's units; large ones have no decimals). */
export function formatMetric(key: string, value: number): string {
  if (key === "mae" || key === "rmse") return formatWhole(value, "none");
  return value.toFixed(value >= 0.995 ? 3 : 2);
}

export const formatStat = (key: string, s: MetricStat): string => `${formatMetric(key, s.mean)} (± ${formatMetric(key, s.std)})`;

const row = (p: PredictionPayload, model: string): LeaderboardRow | undefined => p.leaderboard.find((r) => r.model === model);
export const bestRow = (p: PredictionPayload) => row(p, p.best_model);
export const baselineRow = (p: PredictionPayload) => row(p, p.baseline_model);

/** Best score first; the simple-guess row stays in the list so it can be compared against. */
export const sortLeaderboard = (p: PredictionPayload): LeaderboardRow[] =>
  [...p.leaderboard].sort((a, b) =>
    diagnosesByError(p)
      ? (a.metrics.mae?.mean ?? Infinity) - (b.metrics.mae?.mean ?? Infinity)
      : (b.metrics[p.primary_metric]?.mean ?? -Infinity) - (a.metrics[p.primary_metric]?.mean ?? -Infinity),
  );

/** The metric the models are ranked and chosen by: typical error for skewed number targets, else the primary metric. */
export const rankMetric = (p: PredictionPayload): string => (diagnosesByError(p) ? "mae" : p.primary_metric);

/** "Best model: Gradient boosting · R² 0.62 (± 0.03) vs simple guess 0.00". When the best does not beat the simple
 *  guess it is only "Best of the trained models": nothing here is good. For a number target whose error comparison is
 *  known it leads with that: "Typical error 44% lower than the simple guess (MAE 500 vs 900) · R² 0.62 (± 0.03)". */
export function headline(p: PredictionPayload): string {
  const best = bestRow(p)?.metrics[p.primary_metric];
  const base = baselineRow(p)?.metrics[p.primary_metric];
  const gain = p.mae_improvement_vs_baseline;
  const noBetter = diagnosesByError(p) && typeof gain === "number" ? gain <= 0 : !!best && !!base && best.mean <= base.mean;
  const lead = noBetter ? "Model in use (does not beat the simple guess)" : "Model in use";
  if (!best) return `${lead}: ${modelLabel(p.best_model)}`;
  const mae = bestRow(p)?.metrics.mae;
  const baseMae = baselineRow(p)?.metrics.mae;
  if (p.task === "regression" && typeof gain === "number" && mae && baseMae) {
    const errors = `MAE ${formatMetric("mae", mae.mean)} vs ${formatMetric("mae", baseMae.mean)}`;
    const text = gain >= 0.005 ? `Typical error ${pctText(gain * 100)} lower than the simple guess (${errors})` : `Typical error no lower than the simple guess (${errors})`;
    return `${lead}: ${modelLabel(p.best_model)} · ${text} · ${metricName(p.primary_metric)} ${formatStat(p.primary_metric, best)}`;
  }
  const guess = base ? ` vs simple guess ${formatMetric(p.primary_metric, base.mean)}` : "";
  return `${lead}: ${modelLabel(p.best_model)} · ${metricName(p.primary_metric)} ${formatStat(p.primary_metric, best)}${guess}`;
}

// ---- Fit diagnostics -----------------------------------------------------------------------------------------

export interface FitInfo {
  label: string;
  tone: "success" | "warning" | "danger" | "neutral";
  help: string;
}

export const FIT_INFO: Record<FitLabel, FitInfo> = {
  good: { label: "Good fit", tone: "success", help: "Scores about the same on rows it learned from and on rows it has never seen." },
  overfitting: {
    label: "Overfitting", tone: "warning",
    help: "Scores much higher on data it learned from than on new data — it memorised noise. Trust the held-out score, not the training score.",
  },
  overfitting_severe: {
    label: "Severe overfitting", tone: "danger",
    help: "Scores far higher on data it learned from than on new data — it memorised noise. Trust the held-out score, not the training score.",
  },
  no_signal: { label: "No signal", tone: "neutral", help: "Barely beats the simple guess on new data: the inputs do not explain this target." },
};

export const UNSTABLE_HELP = "The score changes a lot between the test rounds, so it is less certain than it looks.";

export const fitInfo = (row: Pick<LeaderboardRow, "fit">): FitInfo | null => (row.fit ? FIT_INFO[row.fit] ?? null : null);

export const diagnosesByError = (p: PredictionPayload): boolean => p.diagnostic_metric === "mae";

export const trainScoreHeader = (p: PredictionPayload): string => (diagnosesByError(p) ? "Error on training rows" : "Score on training rows");
export const TRAIN_SCORE_HELP = "How the model does on the rows it learned from. It shows memorisation, so it is not used for ranking: a big difference from the unseen-rows result means it memorised.";

export function trainScoreText(p: PredictionPayload, row: LeaderboardRow): string {
  if (diagnosesByError(p)) return typeof row.train_mae === "number" ? formatMetric("mae", row.train_mae) : "—";
  return typeof row.train === "number" ? formatMetric(p.primary_metric, row.train) : "—";
}

export const SKEWED_R2_NOTE = "R² is pulled down by a few extreme values — typical error is the better guide here.";
/** Only when it is true: a skewed number target whose R² on unseen rows is actually low (under 0.5). */
export const SKEWED_R2_LOW = 0.5;
export function skewedR2Note(p: PredictionPayload): string | null {
  const r2 = bestRow(p)?.metrics.r2?.mean;
  return p.task === "regression" && p.skewed_target && typeof r2 === "number" && r2 < SKEWED_R2_LOW ? SKEWED_R2_NOTE : null;
}

export interface FitBanner {
  tone: "warning" | "info";
  text: string;
}

/** Banners about the best model's fit: possible overfitting, then instability. */
export function fitBanners(p: PredictionPayload): FitBanner[] {
  const out: FitBanner[] = [];
  const fit = p.fit_summary;
  if (!fit) return out;
  if (fit.fit === "overfitting" || fit.fit === "overfitting_severe")
    out.push({ tone: "warning", text: "The best model may be overfitting — trust the held-out score, not the training score" });
  if (fit.unstable) out.push({ tone: "info", text: "Scores vary a lot between data splits — treat with caution" });
  return out;
}

export function imbalanceNote(p: PredictionPayload): string | null {
  if (!p.imbalanced || typeof p.minority_share !== "number") return null;
  return `Rare outcome (${pctText(p.minority_share * 100)}) — classes were weighted so the model doesn't just predict the common case`;
}

export const logScaleNote = (p: PredictionPayload): string | null =>
  p.target_transform === "log1p" ? "Trained on a log scale because a few very large values dominate" : null;

export function learningCurveInsight(lc: LearningCurve): string {
  return lc.more_data_helps
    ? "More data would likely improve this model"
    : "More data is unlikely to help — the model has learned what this data can teach";
}

export function learningCurveChart(lc: LearningCurve, title: string): ChartSpec {
  const error = lc.metric === "mae";
  return {
    id: "prediction_learning_curve", type: "line", title, x: "rows",
    ...(error ? { y: "Typical error (lower is better)" } : {}),
    subtitle: `${error ? "Typical error" : "Score"} on training rows vs unseen rows as the model is given more rows to learn from`,
    series: [{ key: "cv", label: "Unseen rows" }, { key: "train", label: "Training rows" }],
    data: lc.sizes.map((n, i) => ({ rows: n, cv: lc.cv[i], train: lc.train[i] })),
    insight: learningCurveInsight(lc),
  };
}

export function leakageBannerText(p: Pick<PredictionPayload, "suspiciously_good" | "leakage_warning">): string | null {
  if (!p.suspiciously_good && !p.leakage_warning) return null;
  const features = p.leakage_warning?.features ?? [];
  const who = features.length ? features.join(", ") : "some inputs";
  return `Results look too good to be true — ${who} may leak the answer`;
}

export const WEAK_MODEL_TEXT = "This model barely beats a simple guess — don't rely on it";

/** Deterministic lines drawn only from the computed results. */
export function predictionInsights(p: PredictionPayload): string[] {
  const out: string[] = [];
  const best = bestRow(p)?.metrics[p.primary_metric];
  const base = baselineRow(p)?.metrics[p.primary_metric];
  if (best && base) {
    if (p.task === "regression") {
      out.push(
        best.mean > 0
          ? `${modelLabel(p.best_model)} explains ${pctText(best.mean * 100)} of the variation in ${p.target} on unseen rows; a simple guess explains none.`
          : `${modelLabel(p.best_model)} does no better than the average on unseen rows.`,
      );
    } else {
      out.push(
        `${modelLabel(p.best_model)} scores ${formatMetric("f1_macro", best.mean)} macro F1 on unseen rows, against ${formatMetric("f1_macro", base.mean)} for always guessing the most common class.`,
      );
    }
  }
  const top = p.importance[0];
  if (top) out.push(`${top.feature} matters most: it accounts for ${pctText(top.share * 100)} of the model's accuracy.`);
  return out;
}

export function importanceInsight(p: PredictionPayload): string | undefined {
  const top = p.importance[0];
  return top ? `${top.feature} drives ${pctText(top.share * 100)} of the model's accuracy` : undefined;
}

/** Correct share of the confusion matrix, from its counts. */
export function confusionAccuracy(cm: { counts: number[][] }): { correct: number; total: number } {
  let correct = 0;
  let total = 0;
  cm.counts.forEach((r, i) =>
    r.forEach((n, j) => {
      total += n;
      if (i === j) correct += n;
    }),
  );
  return { correct, total };
}

export function scatterInsight(p: PredictionPayload): string | undefined {
  const mae = bestRow(p)?.metrics.mae;
  return mae ? `Predictions are typically off by ${formatMetric("mae", mae.mean)} (± ${formatMetric("mae", mae.std)}) on unseen rows` : undefined;
}

export function confusionInsight(p: PredictionPayload): string | undefined {
  if (!p.confusion_matrix) return undefined;
  const { correct, total } = confusionAccuracy(p.confusion_matrix);
  return total > 0 ? `${correct.toLocaleString()} of ${total.toLocaleString()} unseen rows were classified correctly (${pctText((correct / total) * 100)})` : undefined;
}

// ---- Forecast wording ----------------------------------------------------------------------------------------

export function forecastInsight(f: ForecastPayload): string | null {
  const last = f.history[f.history.length - 1];
  const end = f.forecast[f.forecast.length - 1];
  if (!last || !end) return null;
  const name = f.metric_label;
  const when = `by ${periodName(end.label)}`;
  if (last.value === 0) return `${name} is projected at ${formatValue(end.value, f.unit)} ${when}`;
  const pct = ((end.value - last.value) / Math.abs(last.value)) * 100;
  if (Math.abs(pct) < 0.5) return `${name} is projected to stay roughly flat ${when}`;
  return `${name} is projected to ${pct > 0 ? "rise" : "fall"} ${pctText(pct)} ${when}, compared with the latest period`;
}

export function holdoutText(f: ForecastPayload): string {
  const { periods, mae, mape } = f.holdout;
  const pct = mape !== undefined ? ` (${pctText(mape)})` : "";
  return `Typical error on recent periods: ${formatWhole(mae, f.unit)}${pct}, measured by forecasting the last ${horizonLabel(periods, f.granularity)} and comparing with what happened.`;
}

/** Which method produced the forecast, how it was chosen, and what the other methods scored on the same recent periods. */
export function forecastMethodNotes(f: ForecastPayload): string[] {
  const out: string[] = [];
  const chosen = f.model_selected ?? f.model;
  if (chosen) out.push(`Method: ${modelLabel(chosen)}${f.holdout_note ? `. ${f.holdout_note}.` : "."}`);
  const tried = f.candidates ?? [];
  if (tried.length > 1) {
    out.push(
      `Typical error on those periods, by method: ${[...tried]
        .sort((a, b) => a.holdout_mae - b.holdout_mae)
        .map((c) => `${modelLabel(c.model)} ${formatWhole(c.holdout_mae, f.unit)}`)
        .join(", ")}.`,
    );
  }
  return out;
}

/** Null for results stored before `seasonal_considered` existed: the reason for "not seasonal" is unknown there. */
export const seasonalNote = (f: ForecastPayload): string | null =>
  f.seasonal
    ? "The forecast follows a repeating seasonal pattern found in your history."
    : f.seasonal_considered === undefined
      ? null
      : f.seasonal_considered
      ? "Seasonal models were tried but a non-seasonal one was more accurate."
      : "No seasonal pattern was tried: that needs at least two full cycles of history.";

// ---- Run option state ----------------------------------------------------------------------------------------

export interface OptionState {
  target: string | null;
  /** "" = let the forecast pick (recommended). */
  metric: string;
  horizon: number;
}

export const initialOptions: OptionState = { target: null, metric: "", horizon: DEFAULT_HORIZON };

/** The options to send: only for the predictive features that are selected. */
export function buildRunOptions(selected: string[], state: OptionState): RunOptions {
  const out: RunOptions = {};
  if (selected.includes("prediction") && state.target) out.prediction = { target: state.target };
  if (selected.includes("forecast")) out.forecast = { horizon: state.horizon, ...(state.metric ? { metric: state.metric } : {}) };
  return out;
}

/** Why the run cannot start yet, or null. */
export function missingOption(selected: string[], state: OptionState): string | null {
  if (selected.includes("prediction") && !state.target) return "Choose a column to predict.";
  if (selected.includes("whatif") && !selected.includes("prediction") && !selected.includes("kpis")) return "The what-if simulator needs Prediction or KPIs selected too.";
  return null;
}
