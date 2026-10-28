import { formatValue } from "./format";
import { pctText } from "./insights";
import { driverByName, formatDriverValue, percentChange, probabilityText } from "./whatif";
import type { CounterfactualResult, Driver, Goal, NumericDriver, InputValue, Outcome, SuggestedChange, WhatIfConfig } from "./whatif";

// ---- Guided questions: one-click presets on the top drivers -----------------------------------------------------

export const QUESTION_DRIVERS = 3;
export const PERCENT_STEPS: readonly number[] = [-25, -10, 10, 25];
export const MAX_CATEGORY_PRESETS = 4;

export interface Preset {
  /** Stable key within the question. */
  id: string;
  label: string;
  value: InputValue;
  /** "distance: 120 → 132", from the usual value */
  description: string;
}

export interface Question {
  driver: Driver;
  prompt: string;
  presets: Preset[];
}

const signedPct = (p: number) => `${p > 0 ? "+" : "−"}${Math.abs(p)}%`;

const isWhole = (driver: NumericDriver) => [driver.min, driver.max, driver.baseline, driver.p5, driver.p95].every((v) => v === undefined || Number.isInteger(v));

/** The preset value: inside the range the data covers, a whole number when the input is one. It is not snapped to the
 *  slider's step grid, so a "+10%" button really is +10%. */
function presetValue(driver: NumericDriver, wanted: number): number {
  const bounded = Math.min(driver.max, Math.max(driver.min, wanted));
  return isWhole(driver) ? Math.round(bounded) : Number(bounded.toPrecision(6));
}

function numericPresets(driver: NumericDriver, current: number): Preset[] {
  const seen = new Set<number>([current]);
  const out: Preset[] = [];
  for (const step of PERCENT_STEPS) {
    // number drivers move by a share of their current value; percent drivers (KPI mode) by that many points
    const wanted = driver.kind === "percent" ? current + step : current * (1 + step / 100);
    const value = presetValue(driver, wanted);
    if (seen.has(value)) continue; // already there, past the data's edge, or on the same step as another preset
    seen.add(value);
    const actual = driver.kind === "percent" ? Math.round(value - current) : Math.round(((value - current) / Math.abs(current)) * 100);
    if (actual === 0) continue;
    out.push({
      id: String(step), value, label: signedPct(actual),
      description: `${driver.name}: ${formatDriverValue(driver, current)} → ${formatDriverValue(driver, value)}`,
    });
  }
  return out;
}

/** "What if <driver> changes by..." for the first few drivers (the model's most influential inputs): numbers move by
 *  10% or 25% of their usual value, never past the range the data covers; categories offer the other options. The
 *  presets are relative to the usual (baseline) value, so they stay put while one of them is applied. */
export function guidedQuestions(config: WhatIfConfig): Question[] {
  return config.drivers.slice(0, QUESTION_DRIVERS).flatMap((driver): Question[] => {
    const current = config.baseline_inputs[driver.name] ?? driver.baseline;
    if (driver.kind === "categorical") {
      const presets = driver.categories
        .filter((c) => c !== current)
        .slice(0, MAX_CATEGORY_PRESETS)
        .map((c) => ({ id: c, label: c, value: c, description: `${driver.name}: ${current} → ${c}` }));
      return presets.length ? [{ driver, prompt: `What if ${driver.name} is…`, presets }] : [];
    }
    if (driver.kind === "percent" || Number(current) !== 0) {
      const presets = numericPresets(driver, Number(current));
      return presets.length ? [{ driver, prompt: `What if ${driver.name} changes by…`, presets }] : [];
    }
    return []; // a percentage of zero is zero
  });
}

// ---- Goals -------------------------------------------------------------------------------------------------------

export const DEFAULT_GOAL_PCT = 10;
export const MAX_GOAL_PCT = 1000;

/** The goal to send, or null while the form is not valid. */
export function buildGoal(task: WhatIfConfig["task"], form: { targetClass: string; direction: "up" | "down"; pct: number }): Goal | null {
  if (task === "classification") return form.targetClass ? { target_class: form.targetClass } : null;
  if (!Number.isFinite(form.pct) || form.pct <= 0 || form.pct > MAX_GOAL_PCT) return null;
  return { change_pct: form.direction === "up" ? form.pct : -form.pct };
}

export function goalText(goal: Goal, target: string): string {
  if (goal.target_class !== undefined) return `${target} = ${goal.target_class}`;
  const pct = goal.change_pct ?? 0;
  const about = goal.target_value !== undefined ? ` (about ${formatValue(goal.target_value, "none")})` : "";
  return `${target} ${pct >= 0 ? "up" : "down"} ${pctText(pct)}${about}`;
}

// ---- Suggestions -------------------------------------------------------------------------------------------------

export function changeText(config: WhatIfConfig, c: SuggestedChange): string {
  const driver = driverByName(config, c.driver);
  const from = driver ? formatDriverValue(driver, c.from) : String(c.from);
  const to = driver ? formatDriverValue(driver, c.to) : String(c.to);
  const rel = typeof c.from === "number" && typeof c.to === "number" ? percentChange(c.from, c.to) : null;
  return `${c.driver}: ${from} → ${to}${rel ? ` (${rel})` : ""}`;
}

/** The estimate a suggestion leads to, with its 90% range or shortlist when the model has one. */
export function estimateText(config: WhatIfConfig, goal: Goal, out: Outcome): string {
  const target = config.target ?? "value";
  if (config.task === "classification") {
    const chance = goal.target_class !== undefined ? out.probabilities?.[goal.target_class] : undefined;
    const parts = [`Most likely: ${out.predicted_class ?? "—"}`];
    if (goal.target_class !== undefined && chance !== undefined) parts.push(`chance of ${goal.target_class}: ${probabilityText(chance)}`);
    if (out.likely_set && out.likely_set.length > 1) parts.push(`likely outcomes: ${out.likely_set.join(", ")}`);
    return parts.join(" · ");
  }
  const parts = [`Estimated ${target}: ${formatValue(out.value, "none")}`];
  if (out.range) {
    const span = `${formatValue(out.range.low, "none")} to ${formatValue(out.range.high, "none")}`;
    parts.push(typeof config.range_coverage === "number" ? `range ${span} (held for ${Math.round(config.range_coverage * 100)}% of unseen rows)` : `90% range ${span}`);
  }
  return parts.join(" · ");
}

export const SUGGESTION_NOTE_FALLBACK = "Suggestions show associations in your data, not proven causes.";

export const noSuggestionText = (r: CounterfactualResult): string =>
  r.already_achieved ? "You're already there: the current inputs already give this outcome." : "No change within the range your data covers reaches this goal.";
