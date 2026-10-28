import { formatMetric, baselineRow, bestRow, modelLabel } from "./predictions";
import type { PredictionPayload } from "./predictions";
import { pctText } from "./insights";

// ---- The plain-language answer to "Can we predict <target>?" -------------------------------------------------
// Everything here is worded from numbers the backend already computed on unseen rows; nothing is estimated here.

export type Verdict = "yes" | "caution" | "no";

export const TIME_ASSUMPTION = "Assumes future data behaves like the past";

export interface Reliability {
  /** 1..MAX_DOTS filled dots. */
  dots: number;
  label: string;
  /** Why the dots are not full. */
  reasons: string[];
}

export const MAX_DOTS = 5;

const isOverfit = (p: PredictionPayload) => p.fit_summary?.fit === "overfitting" || p.fit_summary?.fit === "overfitting_severe";
const noSignal = (p: PredictionPayload) => p.fit_summary?.fit === "no_signal";
const bestIsTied = (p: PredictionPayload) => !!bestRow(p)?.tied || (p.tied_with?.length ?? 0) > 0;

export function verdict(p: PredictionPayload): Verdict {
  if (p.weak_model || noSignal(p)) return "no";
  if (p.suspiciously_good || p.leakage_warning || isOverfit(p) || p.fit_summary?.unstable) return "caution";
  return "yes";
}

/** Dots out of five from the flags that already exist: weak / no signal, too good to be true, overfitting, unstable
 *  scores and tied models. Never fewer than one. */
export function reliability(p: PredictionPayload): Reliability {
  const reasons: string[] = [];
  let dots = MAX_DOTS;
  if (p.weak_model || noSignal(p)) {
    dots = 1;
    reasons.push("Barely better than a simple guess");
  }
  if (p.suspiciously_good || p.leakage_warning) {
    dots = Math.min(dots, 2);
    reasons.push("Results look too good to be true");
  }
  if (p.fit_summary?.fit === "overfitting_severe") {
    dots -= 2;
    reasons.push("Severe overfitting");
  } else if (p.fit_summary?.fit === "overfitting") {
    dots -= 1;
    reasons.push("May be overfitting");
  }
  if (p.fit_summary?.unstable) {
    dots -= 1;
    reasons.push("Scores vary between test rounds");
  }
  if (bestIsTied(p)) {
    dots -= 1;
    reasons.push("Several models scored the same");
  }
  dots = Math.max(1, dots);
  const label = dots >= 5 ? "High" : dots === 4 ? "Good" : dots === 3 ? "Fair" : "Low";
  return { dots, label, reasons };
}

const mae = (p: PredictionPayload) => bestRow(p)?.metrics.mae?.mean;

/** "within ±61" or, for ranges that scale with the estimate, "within about −32% / +47% of the estimate". */
function rangeText(p: PredictionPayload): string | null {
  const iv = p.interval;
  if (!iv || !Number.isFinite(iv.q)) return null;
  if (iv.kind === "log") return `within about −${pctText((1 - Math.exp(-iv.q)) * 100)} / +${pctText((Math.exp(iv.q) - 1) * 100)} of the estimate`;
  return `within ±${formatMetric("mae", iv.q)}`;
}

const asPct = (share: number) => `${Math.round(share * 100)}%`;

function regressionSentence(p: PredictionPayload, lead: string): string {
  const typical = mae(p);
  const guess = baselineRow(p)?.metrics.mae?.mean;
  const range = rangeText(p);
  if (verdict(p) === "no") {
    const against =
      typeof guess === "number" && typical !== undefined
        ? ` (typical error ${formatMetric("mae", typical)}, against ${formatMetric("mae", guess)} for always guessing the average)`
        : "";
    return `${lead} — it barely beats a simple guess${against}, so don't rely on its numbers.`;
  }
  if (typical === undefined) return `${lead} — but the typical error was not recorded for this run.`;
  const parts = [`typically within ±${formatMetric("mae", typical)}`];
  if (range) parts.push(`and 9 in 10 predictions fall ${range} (90% range)`);
  return `${lead} — ${parts.join(", ")}.`;
}

function classificationSentence(p: PredictionPayload, lead: string): string {
  const best = bestRow(p)?.metrics;
  const guess = baselineRow(p)?.metrics;
  if (!best?.accuracy) return `${lead}.`;
  if (verdict(p) === "no") {
    return `${lead} — it barely beats always guessing the most common outcome (${asPct(best.accuracy.mean)} right against ${guess?.accuracy ? asPct(guess.accuracy.mean) : "—"}), so don't rely on it.`;
  }
  const balanced = p.imbalanced && best.balanced_accuracy ? ` (${asPct(best.balanced_accuracy.mean)} when each outcome counts equally, since one is rare)` : "";
  const against = guess?.accuracy ? ` against ${asPct(guess.accuracy.mean)} for always guessing the most common outcome` : "";
  const set = p.prediction_set;
  const shortlist =
    set && typeof set.avg_set_size === "number"
      ? `; its shortlist of likely outcomes (averaging ${set.avg_set_size.toFixed(1)}) holds the right one about 9 in 10 times`
      : "";
  return `${lead} — right on ${asPct(best.accuracy.mean)} of unseen rows${balanced}${against}${shortlist}.`;
}

export function answerTitle(p: PredictionPayload): string {
  return `Can we predict ${p.target}?`;
}

export const VERDICT_LEAD: Record<Verdict, string> = { yes: "Yes", caution: "Yes, with caution", no: "Not reliably" };

/** One plain sentence: the verdict, the typical error and the 90% range (or accuracy and shortlist). */
export function answerSentence(p: PredictionPayload): string {
  const lead = VERDICT_LEAD[verdict(p)];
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
