import { apiFetch } from "./api";
import { formatValue, formatWhole } from "./format";
import type { PredictionPayload } from "./predictions";

export type DriverKind = "numeric" | "percent" | "categorical";

export interface NumericDriver {
  name: string;
  kind: "numeric" | "percent";
  min: number;
  max: number;
  step: number;
  /** The typical range: 90% of the data lies between these. Percent drivers (formula mode) have none. */
  p5?: number;
  p95?: number;
  /** Percent drivers: a change beyond this many points is flagged as large. */
  large_change?: number;
  baseline: number;
  role?: string;
  kpis?: string[];
}

export interface CategoricalDriver {
  name: string;
  kind: "categorical";
  categories: string[];
  baseline: string;
}

export type Driver = NumericDriver | CategoricalDriver;
export type InputValue = number | string;
export type Inputs = Record<string, InputValue>;

export interface WhatIfConfig {
  mode: "model" | "formula";
  drivers: Driver[];
  baseline_inputs: Inputs;
  target?: string;
  task?: "regression" | "classification";
  error_band?: number | null;
  /** Which error `error_band` is: "mae" (typical error) or "rmse" (older runs). */
  error_metric?: "mae" | "rmse" | null;
  weak_model?: boolean;
  suspiciously_good?: boolean;
  leakage_warning?: PredictionPayload["leakage_warning"];
  /** False when the model found no clear drivers, so the inputs shown are just the first columns. */
  drivers_from_importance?: boolean;
  warning?: string;
  /** Share (0..1) of unseen holdout rows that fell inside the model's range or shortlist; null when not measured. */
  range_coverage?: number | null;
  /** Set when the what-if uses a different model from the best-scoring one (for example the GPU-only model). */
  model_note?: string | null;
}

export type WhatIfState = { status: "unavailable"; reason: string } | ({ status: "ok" } & WhatIfConfig);

export interface FormulaKpiOut {
  id: string;
  label: string;
  value: number;
  unit: string;
  baseline_value?: number;
  delta?: number;
}

export interface Outcome {
  value?: number;
  error_band?: number;
  /** 90% range around `value` (number targets). */
  range?: { low: number; high: number; level: number };
  /** Shortlist of likely classes, most probable first (class targets). */
  likely_set?: string[];
  probabilities?: Record<string, number>;
  predicted_class?: string;
  kpis?: FormulaKpiOut[];
}

export interface SimulateResult {
  output: Outcome;
  baseline_output: Outcome;
  /** regression: a number; classification: change in probability per class; formula: change per KPI id */
  delta: number | Record<string, number>;
  warnings: { driver: string; kind: string }[];
}

export interface Scenario {
  id: string;
  name: string;
  inputs: Inputs;
  outputs: { output: Outcome; baseline_output: Outcome; delta: SimulateResult["delta"] };
  created_at: string;
}

export const MAX_COMPARE = 4;
export const MAX_SCENARIO_NAME = 60;
export const DEBOUNCE_MS = 250;
export const WHATIF_DISCLAIMER = "Estimates from a model trained on your data — not guarantees";
export const FORMULA_DISCLAIMER = "Recomputed from your KPI formulas — a mechanical what-if, not a prediction";
export const whatIfDisclaimer = (config: WhatIfConfig): string => (config.mode === "formula" ? FORMULA_DISCLAIMER : WHATIF_DISCLAIMER);
export const NO_DRIVERS_NOTE = "The model found no clear drivers — these inputs are shown in column order";

export function getWhatIf(results: Record<string, unknown> | undefined): WhatIfState | null {
  const w = results?.whatif as (Partial<WhatIfConfig> & { status?: string; reason?: string }) | undefined;
  if (!w) return null;
  if (w.status === "unavailable") return { status: "unavailable", reason: w.reason ?? "The what-if simulator is not available for this run." };
  if ((w.mode !== "model" && w.mode !== "formula") || !Array.isArray(w.drivers) || w.drivers.length === 0) return null;
  return { ...(w as WhatIfConfig), baseline_inputs: w.baseline_inputs ?? {}, status: "ok" };
}

const base = (runId: string) => `/api/runs/${runId}/whatif`;

export const simulate = (runId: string, inputs: Inputs) =>
  apiFetch<SimulateResult>(`${base(runId)}/simulate`, { method: "POST", body: JSON.stringify({ inputs }) });
export interface SuggestedChange {
  driver: string;
  from: InputValue;
  to: InputValue;
}

export interface Suggestion {
  changes: SuggestedChange[];
  output: Outcome;
  /** False for the closest attempt when nothing reaches the goal. */
  achieved: boolean;
  warnings: { driver: string; kind: string }[];
}

/** class targets: the outcome to reach; number targets: the percentage change to the estimate. */
export interface Goal {
  target_class?: string;
  change_pct?: number;
  /** Echoed back for number goals: the value the estimate has to reach. */
  target_value?: number;
}

export interface CounterfactualResult {
  goal: Goal;
  current: Outcome;
  found: boolean;
  already_achieved: boolean;
  suggestions: Suggestion[];
  note: string;
  model_note?: string | null;
}

export const counterfactual = (runId: string, inputs: Inputs, goal: Goal) =>
  apiFetch<CounterfactualResult>(`${base(runId)}/counterfactual`, { method: "POST", body: JSON.stringify({ inputs, goal }) });
export const listScenarios = (runId: string) => apiFetch<Scenario[]>(`${base(runId)}/scenarios`);
export const createScenario = (runId: string, name: string, inputs: Inputs) =>
  apiFetch<Scenario>(`${base(runId)}/scenarios`, { method: "POST", body: JSON.stringify({ name, inputs }) });
export const deleteScenario = (runId: string, id: string) => apiFetch<void>(`${base(runId)}/scenarios/${id}`, { method: "DELETE" });

// ---- Drivers -------------------------------------------------------------------------------------------------

/** Keeps a slider value inside what the data covers and on the step grid; the UI can never ask for more. */
export function clampToDriver(driver: NumericDriver, value: number): number {
  if (!Number.isFinite(value)) return driver.baseline;
  const bounded = Math.min(driver.max, Math.max(driver.min, value));
  if (!(driver.step > 0)) return bounded;
  const snapped = driver.min + Math.round((bounded - driver.min) / driver.step) * driver.step;
  return Math.min(driver.max, Math.max(driver.min, Number(snapped.toPrecision(12))));
}

export function formatDriverValue(driver: Driver, value: InputValue): string {
  if (driver.kind === "categorical") return String(value);
  const n = Number(value);
  if (driver.kind === "percent") return `${n > 0 ? "+" : ""}${formatValue(n, "none")}%`;
  return formatValue(n, "none");
}

const pct = (driver: NumericDriver, v: number) => (driver.max === driver.min ? 0 : ((v - driver.min) / (driver.max - driver.min)) * 100);

export const hasTypicalRange = (driver: NumericDriver): boolean => driver.p5 !== undefined && driver.p95 !== undefined;

/** Where the typical range sits on the slider track, as percentages of its width (nothing when there is none). */
export function typicalRange(driver: NumericDriver): { left: number; width: number } {
  if (driver.p5 === undefined || driver.p95 === undefined) return { left: 0, width: 0 };
  const left = Math.max(0, Math.min(100, pct(driver, driver.p5)));
  const right = Math.max(left, Math.min(100, pct(driver, driver.p95)));
  return { left, width: right - left };
}

export const isOutsideTypical = (driver: NumericDriver, value: number): boolean =>
  driver.p5 !== undefined && driver.p95 !== undefined && (value < driver.p5 || value > driver.p95);

/** Percent drivers: a bigger change than `large_change` points. */
export const isLargeChange = (driver: NumericDriver, value: number): boolean =>
  driver.large_change !== undefined && Math.abs(value - driver.baseline) > driver.large_change;

export const driverByName = (config: WhatIfConfig, name: string): Driver | undefined => config.drivers.find((d) => d.name === name);

/** The value a driver has in a scenario: its saved input, else the baseline. */
export const inputOf = (config: WhatIfConfig, inputs: Inputs, name: string): InputValue =>
  inputs[name] ?? config.baseline_inputs[name] ?? driverByName(config, name)?.baseline ?? "";

export const changedCount = (config: WhatIfConfig, inputs: Inputs): number =>
  config.drivers.filter((d) => inputs[d.name] !== undefined && inputs[d.name] !== config.baseline_inputs[d.name]).length;

// ---- Wording -------------------------------------------------------------------------------------------------

export const nearEdgeText = (driver: string): string =>
  `${driver} is outside the range most of your data covers, so the estimate there is less reliable.`;

export const largeChangeText = (driver: string): string => `${driver} is a large change, so read the result with care.`;

/** A caution line for a simulate warning, or null for kinds the UI does not know. */
export const warningText = (w: { driver: string; kind: string }): string | null =>
  w.kind === "near_edge" ? nearEdgeText(w.driver) : w.kind === "large_change" ? largeChangeText(w.driver) : null;

/** "± 1,234 typical error (MAE)" */
export const errorBandText = (band: number, metric: WhatIfConfig["error_metric"]): string =>
  `± ${formatWhole(band, "none")} typical error (${metric === "mae" ? "MAE" : "RMSE"})`;

/** "+1,240" / "-80" with the sign always shown. */
export const signed = (n: number, unit?: string): string => `${n > 0 ? "+" : n < 0 ? "−" : ""}${formatValue(Math.abs(n), unit ?? "none")}`;

/** A KPI's change: percentage KPIs change in points ("+1.2 pts"), everything else in its own unit. */
export const signedChange = (n: number, unit?: string): string =>
  unit === "percent" ? `${n > 0 ? "+" : n < 0 ? "−" : ""}${formatValue(Math.abs(n), "none")} pts` : signed(n, unit);

export function percentChange(from: number, to: number): string | null {
  if (!Number.isFinite(from) || from === 0) return null;
  const p = ((to - from) / Math.abs(from)) * 100;
  return `${p > 0 ? "+" : p < 0 ? "−" : ""}${Math.abs(p) >= 10 ? Math.round(Math.abs(p)) : Number(Math.abs(p).toFixed(1))}%`;
}

export const probabilityText = (p: number): string => `${Math.round(p * 1000) / 10}%`;

// ---- Scenario comparison -------------------------------------------------------------------------------------

export interface CompareColumn {
  key: string;
  title: string;
  inputs: Inputs;
  output: Outcome;
}

export interface CompareRow {
  label: string;
  cells: string[];
  group: "input" | "output";
}

/** Baseline plus up to MAX_COMPARE scenarios, side by side. In formula mode the baseline's KPI values come from what
 *  the saved scenarios were compared against (only KPIs that read a moved column are reported). */
export function compareColumns(config: WhatIfConfig, baselineOutput: Outcome | undefined, scenarios: Scenario[]): CompareColumn[] {
  const shown = scenarios.slice(0, MAX_COMPARE);
  let baseline = baselineOutput;
  if (config.mode === "formula") {
    const kpis = new Map<string, FormulaKpiOut>();
    shown.forEach((s) => s.outputs.baseline_output.kpis?.forEach((k) => kpis.set(k.id, k)));
    baseline = { kpis: [...kpis.values()] };
  }
  const cols: CompareColumn[] = [];
  if (baseline) cols.push({ key: "baseline", title: "Baseline", inputs: {}, output: baseline });
  shown.forEach((s) => cols.push({ key: s.id, title: s.name, inputs: s.inputs, output: s.outputs.output }));
  return cols;
}

export function compareRows(config: WhatIfConfig, cols: CompareColumn[]): CompareRow[] {
  const rows: CompareRow[] = config.drivers.map((d) => ({
    label: d.name,
    group: "input",
    cells: cols.map((c) => formatDriverValue(d, inputOf(config, c.inputs, d.name))),
  }));
  const outs: CompareRow[] = [];
  if (config.mode === "model" && config.task === "classification") {
    outs.push({ label: "Most likely outcome", group: "output", cells: cols.map((c) => c.output.predicted_class ?? "—") });
    const classes = [...new Set(cols.flatMap((c) => Object.keys(c.output.probabilities ?? {})))];
    classes.forEach((k) =>
      outs.push({ label: `Chance of ${k}`, group: "output", cells: cols.map((c) => (c.output.probabilities?.[k] !== undefined ? probabilityText(c.output.probabilities[k]) : "—")) }),
    );
  } else if (config.mode === "model") {
    outs.push({ label: `Estimated ${config.target ?? "value"}`, group: "output", cells: cols.map((c) => formatValue(c.output.value, "none")) });
  } else {
    const kpis = new Map<string, FormulaKpiOut>();
    cols.forEach((c) => c.output.kpis?.forEach((k) => kpis.set(k.id, k)));
    const baselineKpis = cols.find((c) => c.key === "baseline")?.output.kpis ?? [];
    kpis.forEach((k) =>
      outs.push({
        label: k.label,
        group: "output",
        // a scenario that did not move a column this KPI reads leaves it at its baseline value
        cells: cols.map((c) => {
          const hit = c.output.kpis?.find((x) => x.id === k.id) ?? baselineKpis.find((x) => x.id === k.id);
          return hit ? formatValue(hit.value, hit.unit) : "—";
        }),
      }),
    );
  }
  return [...rows, ...outs];
}
