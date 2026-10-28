import { baselineRow, bestRow, diagnosesByError, formatMetric, metricName, modelLabel } from "./predictions";
import type { PredictionPayload } from "./predictions";
import { pctText } from "./insights";

// ---- The plain-language answer to "Can we predict <target>?" -------------------------------------------------
// Everything here is worded from numbers the backend already computed on unseen rows; nothing is estimated here.

export type Verdict = "yes" | "caution" | "no";

export const TIME_ASSUMPTION = "Assumes future data behaves like the past";

export interface ReliabilityReason {
  text: string;
  /** danger / warning only for the flags that mean the numbers should not be trusted (weak, too good to be true). */
  tone: "danger" | "warning" | "neutral";
}

export interface Reliability {
  /** 1..MAX_DOTS filled dots. */
  dots: number;
  label: string;
  /** Why the dots are not full, shortest first. */
  reasons: ReliabilityReason[];
}

export const MAX_DOTS = 5;

const isOverfit = (p: PredictionPayload) => p.fit_summary?.fit === "overfitting" || p.fit_summary?.fit === "overfitting_severe";
const noSignal = (p: PredictionPayload) => p.fit_summary?.fit === "no_signal";
const bestIsTied = (p: PredictionPayload) => !!bestRow(p)?.tied || (p.tied_with?.length ?? 0) > 0;

/** Whether the model in use beats the simple guess on the metric the models are ranked by. */
export function beatsBaseline(p: PredictionPayload): boolean {
  const best = bestRow(p)?.metrics;
  const base = baselineRow(p)?.metrics;
  if (!best || !base) return true;
  if (diagnosesByError(p)) return typeof p.mae_improvement_vs_baseline === "number" ? p.mae_improvement_vs_baseline > 0 : (best.mae?.mean ?? 0) < (base.mae?.mean ?? Infinity);
  const key = p.primary_metric;
  return !best[key] || !base[key] || best[key].mean > base[key].mean;
}

const isWeak = (p: PredictionPayload) => p.weak_model || noSignal(p) || !beatsBaseline(p);
const tooGood = (p: PredictionPayload) => p.suspiciously_good || !!p.leakage_warning;

export function verdict(p: PredictionPayload): Verdict {
  if (isWeak(p)) return "no";
  if (tooGood(p) || isOverfit(p) || p.fit_summary?.unstable) return "caution";
  return "yes";
}

/** "Too good to be true: distance may leak the answer", from the leakage flag. */
export function tooGoodText(p: PredictionPayload): string {
  const features = p.leakage_warning?.features ?? [];
  return `Too good to be true: ${features.length ? features.join(", ") : "some inputs"} may leak the answer`;
}

/** Dots out of five from the flags that already exist: weak / no signal / not beating the simple guess, too good to be
 *  true, overfitting, unstable scores and tied models. Never fewer than one, and one when the guess is not beaten. */
export function reliability(p: PredictionPayload): Reliability {
  const reasons: ReliabilityReason[] = [];
  let dots = MAX_DOTS;
  if (isWeak(p)) {
    dots = 1;
    reasons.push({ text: "Barely beats a simple guess", tone: "danger" });
  }
  if (tooGood(p)) {
    dots = Math.min(dots, 2);
    reasons.push({ text: tooGoodText(p), tone: "warning" });
  }
  if (p.fit_summary?.fit === "overfitting_severe") {
    dots -= 2;
    reasons.push({ text: "Severe overfitting", tone: "neutral" });
  } else if (p.fit_summary?.fit === "overfitting") {
    dots -= 1;
    reasons.push({ text: "May be overfitting", tone: "neutral" });
  }
  if (p.fit_summary?.unstable) {
    dots -= 1;
    reasons.push({ text: "Scores vary between test rounds", tone: "neutral" });
  }
  if (bestIsTied(p)) {
    dots -= 1;
    reasons.push({ text: "Several models scored the same", tone: "neutral" });
  }
  dots = Math.max(1, dots);
  const label = dots >= 5 ? "High" : dots === 4 ? "Good" : dots === 3 ? "Fair" : "Low";
  return { dots, label, reasons };
}

const mae = (p: PredictionPayload) => bestRow(p)?.metrics.mae?.mean;

/** "within ±61" or, for ranges that scale with the estimate, "between 32% below and 47% above the estimate". */
function rangeText(p: PredictionPayload): string | null {
  const iv = p.interval;
  if (!iv || !Number.isFinite(iv.q)) return null;
  if (iv.kind === "log") return `between ${pctText((1 - Math.exp(-iv.q)) * 100)} below and ${pctText((Math.exp(iv.q) - 1) * 100)} above the estimate`;
  return `within ±${formatMetric("mae", iv.q)}`;
}

const asPct = (share: number) => `${Math.round(share * 100)}%`;

/** A range wider than the estimate itself, (high - low) / estimate above this, makes the verdict "a rough guide". */
export const WIDE_RANGE_RATIO = 1.0;

type Example = { estimate: number; low: number; high: number };

function rangeExample(p: PredictionPayload): Example | null {
  const iv = p.interval;
  if (!iv || ![iv.example_estimate, iv.example_low, iv.example_high].every((v) => typeof v === "number" && Number.isFinite(v))) return null;
  return { estimate: iv.example_estimate as number, low: iv.example_low as number, high: iv.example_high as number };
}

/** Whether the regression range spans more than the estimate itself (false when the example is not available). */
export function isWideRange(p: PredictionPayload): boolean {
  const ex = rangeExample(p);
  return !!ex && ex.estimate > 0 && (ex.high - ex.low) / ex.estimate > WIDE_RANGE_RATIO;
}

function regressionSentence(p: PredictionPayload, lead: string): string {
  const typical = mae(p);
  const guess = baselineRow(p)?.metrics.mae?.mean;
  const range = rangeText(p);
  if (verdict(p) === "no") {
    const against =
      typeof guess === "number" && typical !== undefined
        ? ` (typical error ${formatMetric("mae", typical)}, against ${formatMetric("mae", guess)} for always guessing the average)`
        : "";
    return `${lead}: typical error is barely better than a simple guess${against}.`;
  }
  if (typical === undefined) return `${lead}, but the typical error was not recorded for this run.`;
  const ex = rangeExample(p);
  if (ex) {
    const seen = p.interval?.holdout_coverage;
    const f = (v: number) => formatMetric("mae", v);
    const held = typeof seen === "number" ? `held for ${asPct(seen)} of unseen rows` : "aims for 9 in 10";
    return `${lead}: typically off by about ${f(typical)}. For an estimate of ${f(ex.estimate)}, the real value is usually between ${f(ex.low)} and ${f(ex.high)} (${held}).`;
  }
  const parts = [`typically within ±${formatMetric("mae", typical)}`];
  if (range) {
    const seen = p.interval?.holdout_coverage;
    parts.push(typeof seen === "number" ? `and the real value fell ${range} for ${asPct(seen)} of unseen rows` : `and it aims for 9 in 10 predictions to fall ${range}`);
  }
  return `${lead}: ${parts.join(", ")}.`;
}

function classificationSentence(p: PredictionPayload, lead: string): string {
  const best = bestRow(p)?.metrics[p.primary_metric];
  const guess = baselineRow(p)?.metrics[p.primary_metric];
  if (!best) return `${lead}.`;
  const against = guess ? ` against ${asPct(guess.mean)} for a simple guess` : "";
  const measure = `counting every outcome equally it scores ${asPct(best.mean)} (${metricName(p.primary_metric)})`;
  if (verdict(p) === "no") return `${lead}: ${measure}${against}.`;
  const set = p.prediction_set;
  const seen = set?.holdout_coverage;
  const shortlist =
    set && typeof set.avg_set_size === "number"
      ? `; its shortlist of likely outcomes (averaging ${set.avg_set_size.toFixed(1)}) ${
          typeof seen === "number" ? `held the right one for ${asPct(seen)} of unseen rows` : "aims to hold the right one 9 in 10 times"
        }`
      : "";
  return `${lead}: ${measure}${against}${shortlist}.`;
}

export function answerTitle(p: PredictionPayload): string {
  return `Can we predict ${p.target}?`;
}

export const ROUGH_GUIDE_LEAD = "Yes, as a rough guide";
export const VERDICT_LEAD: Record<Verdict, string> = { yes: "Yes", caution: "Yes, with caution", no: "Not reliably" };

/** One plain sentence: the verdict, the typical error and the 90% range (or accuracy and shortlist). */
export function answerSentence(p: PredictionPayload): string {
  const v = verdict(p);
  const lead = v === "yes" && p.task === "regression" && isWideRange(p) ? ROUGH_GUIDE_LEAD : VERDICT_LEAD[v];
  return p.task === "regression" ? regressionSentence(p, lead) : classificationSentence(p, lead);
}

/** How the models were tested, in the backend's own words. */
export function validationSentence(p: PredictionPayload): string | null {
  return p.validation?.reason.replace(/\.+$/, "") ?? null;
}

export const isTimeValidated = (p: Pick<PredictionPayload, "validation"> | undefined): boolean => p?.validation?.kind === "time";

/** Shown next to ranges on time-ordered data: the test only looked at later periods than the model learned from. */
export const timeAssumption = (p: Pick<PredictionPayload, "validation"> | undefined): string | null => (isTimeValidated(p) ? TIME_ASSUMPTION : null);

/** How often the 90% range actually held on rows the model never saw, from the holdout check. */
export function rangeCheckText(p: PredictionPayload): string | null {
  const found = p.interval ?? p.prediction_set;
  if (!found) return p.range_unavailable_reason ?? null;
  if (typeof found.holdout_coverage !== "number") return null;
  const what = p.task === "regression" ? "The 90% range" : "The shortlist";
  return `${what} held the true value on ${asPct(found.holdout_coverage)} of rows the model never saw (aiming for 90%).`;
}

/** The range held noticeably less often than promised: say so next to the answer. */
export function rangeWarning(p: PredictionPayload): string | null {
  const found = p.interval ?? p.prediction_set;
  if (!found || typeof found.holdout_coverage !== "number" || found.holdout_coverage >= found.level - 0.1) return null;
  return `The range held on only ${asPct(found.holdout_coverage)} of test rows, so treat it as a rough guide.`;
}

/** "Gradient boosting and Random forest scored the same as Linear model within noise; we use the simplest". */
export function tieText(p: PredictionPayload): string | null {
  const others = p.tied_with ?? [];
  if (others.length === 0) return null;
  const names = others.map(modelLabel).join(" and ");
  return `${names} scored the same as ${modelLabel(p.best_model)} on unseen rows, within the usual spread, so the simplest of them is used.`;
}

export function engineNote(p: PredictionPayload): string | null {
  if (!p.engine) return null;
  return p.engine.gpu ? `Models ran on the GPU${p.engine.device ? ` (${p.engine.device})` : ""}.` : "Models ran on the CPU; the deep-learning model needs the GPU backend.";
}

export function skippedText(s: { model: string; reason: string }): string {
  if (s.model === "tabicl" && /gpu not available/i.test(s.reason)) return "Deep-learning model skipped — no GPU available";
  return `${modelLabel(s.model)} skipped — ${s.reason.charAt(0).toLowerCase()}${s.reason.slice(1)}`;
}

// ---- Drivers -----------------------------------------------------------------------------------------------------

const MAX_DRIVER_SENTENCES = 3;
const MIN_DRIVER_SHARE = 0.05;

/** "Distance is the biggest factor (62%) — ..." One line per top input. The tail names a direction only when the
 *  payload says which way the input pushes (item.direction); otherwise it states only what was measured. */
export function driverSentences(p: PredictionPayload): string[] {
  const items = p.importance.filter((i) => i.share >= MIN_DRIVER_SHARE).slice(0, MAX_DRIVER_SENTENCES);
  return items.map((item, i) => {
    const share = pctText(item.share * 100);
    const rank = i === 0 ? "is the biggest factor" : i === 1 ? "is the next biggest" : "also matters";
    const tail =
      item.direction === "up"
        ? `higher ${item.feature} goes with higher ${p.target}`
        : item.direction === "down"
          ? `higher ${item.feature} goes with lower ${p.target}`
          : i === 0
            ? `the model relies on it most when predicting ${p.target}`
            : `it also helps the model predict ${p.target}`;
    return `${item.feature} ${rank} (${share}) — ${tail}`;
  });
}
