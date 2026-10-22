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

export interface LeaderboardRow {
  model: string;
  metrics: Record<string, MetricStat>;
}

export interface ExcludedFeature {
  column: string;
  reason: string;
  score?: number;
}

export interface ImportanceItem {
  feature: string;
  share: number;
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
  confusion_matrix?: { labels: (string | number)[]; counts: number[][] };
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
  holdout: { periods: number; mae: number; mape?: number };
  interpolated_periods?: string[];
  partial_period_excluded?: boolean;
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
};
export const modelLabel = (id: string): string => MODEL_LABEL[id] ?? id.replace(/_/g, " ");

export const METRIC_NAME: Record<string, string> = {
  r2: "R²", mae: "MAE", rmse: "RMSE", accuracy: "Accuracy", f1_macro: "Macro F1", roc_auc: "ROC-AUC",
};
export const METRIC_HELP: Record<string, string> = {
  r2: "share of variation explained (1 = perfect, 0 = no better than the average)",
  mae: "typical error, in the target's units",
  rmse: "typical error, penalising big misses",
  accuracy: "share of unseen rows classified correctly",
  f1_macro: "balance across classes",
  roc_auc: "ranking quality (0.5 = random)",
};
export const metricName = (key: string): string => METRIC_NAME[key] ?? key;

/** Metric columns shown for each task, in display order (ROC-AUC only appears for two-class targets). */
export const METRICS_BY_TASK: Record<PredictionTask, string[]> = {
  regression: ["r2", "mae", "rmse"],
  classification: ["accuracy", "f1_macro", "roc_auc"],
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
  [...p.leaderboard].sort((a, b) => (b.metrics[p.primary_metric]?.mean ?? -Infinity) - (a.metrics[p.primary_metric]?.mean ?? -Infinity));

/** "Best model: Gradient boosting · R² 0.62 (± 0.03) vs simple guess 0.00". When the best does not beat the simple
 *  guess it is only "Best of the trained models": nothing here is good. */
export function headline(p: PredictionPayload): string {
  const best = bestRow(p)?.metrics[p.primary_metric];
  const base = baselineRow(p)?.metrics[p.primary_metric];
  const lead = best && base && best.mean <= base.mean ? "Best of the trained models" : "Best model";
  if (!best) return `${lead}: ${modelLabel(p.best_model)}`;
  const guess = base ? ` vs simple guess ${formatMetric(p.primary_metric, base.mean)}` : "";
  return `${lead}: ${modelLabel(p.best_model)} · ${metricName(p.primary_metric)} ${formatStat(p.primary_metric, best)}${guess}`;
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

export const seasonalNote = (f: ForecastPayload): string =>
  f.seasonal
    ? "The forecast follows a repeating seasonal pattern found in your history."
    : "No seasonal pattern was fitted: that needs at least two full cycles of history.";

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
