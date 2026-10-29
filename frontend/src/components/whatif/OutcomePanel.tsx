import { ArrowDown, ArrowUp, Info, Minus } from "lucide-react";
import { formatValue } from "../../lib/format";
import { deltaTone } from "../../lib/kpis";
import type { DeltaTone, KpiDirection } from "../../lib/kpis";
import { leakageBannerText, WEAK_MODEL_TEXT } from "../../lib/predictions";
import { TIME_ASSUMPTION } from "../../lib/answer";
import { errorBandText, percentChange, probabilityText, signedChange, warningText, whatIfDisclaimer } from "../../lib/whatif";
import type { FormulaKpiOut, SimulateResult, WhatIfConfig } from "../../lib/whatif";

const TONE: Record<DeltaTone, string> = { good: "text-success", bad: "text-danger", neutral: "text-primary-700" };

function Delta({ delta, tone, unit, from, to }: { delta: number; tone: DeltaTone; unit?: string; from?: number; to?: number }) {
  const Icon = delta > 0 ? ArrowUp : delta < 0 ? ArrowDown : Minus;
  const rel = from !== undefined && to !== undefined && unit !== "percent" ? percentChange(from, to) : null;
  return (
    <span data-testid="delta" data-tone={tone} className={`inline-flex items-center gap-1 text-sm font-semibold tabular-nums ${TONE[tone]}`}>
      <Icon className="h-4 w-4" aria-hidden="true" />
      {delta === 0 ? "No change" : signedChange(delta, unit)}
      {rel && delta !== 0 && <span className="font-normal">({rel})</span>}
      <span className="font-normal text-muted-700">vs baseline</span>
    </span>
  );
}

function Assumption({ show }: { show: boolean }) {
  return show ? (
    <p data-testid="time-assumption" className="text-xs font-medium text-primary-800">
      {TIME_ASSUMPTION}
    </p>
  ) : null;
}

function Regression({ config, result, timeValidated }: { config: WhatIfConfig; result: SimulateResult; timeValidated: boolean }) {
  const value = result.output.value ?? NaN;
  const base = result.baseline_output.value ?? NaN;
  const band = result.output.error_band ?? config.error_band;
  const range = result.output.range;
  return (
    <div className="space-y-2">
      <p className="text-sm text-muted-700">Estimated {config.target}</p>
      <p data-testid="outcome-value" className="text-4xl font-semibold tabular-nums text-primary-900">
        {formatValue(value, "none")}
      </p>
      {range && (
        <p data-testid="outcome-range" className="text-sm font-medium text-primary-800">
          {typeof config.range_coverage === "number"
            ? `Between ${formatValue(range.low, "none")} and ${formatValue(range.high, "none")} (the real value fell inside such a range for ${Math.round(config.range_coverage * 100)}% of unseen rows)`
            : `Aims for 9 in 10 times between ${formatValue(range.low, "none")} and ${formatValue(range.high, "none")}`}
        </p>
      )}
      {range && <Assumption show={timeValidated} />}
      {typeof band === "number" && <p className="text-sm text-muted-700">{errorBandText(band, config.error_metric)}</p>}
      <Delta delta={typeof result.delta === "number" ? result.delta : value - base} tone="neutral" from={base} to={value} />
      <p className="text-xs text-muted-700">Baseline: {formatValue(base, "none")}</p>
    </div>
  );
}

function Classification({ config, result, timeValidated }: { config: WhatIfConfig; result: SimulateResult; timeValidated: boolean }) {
  const probs = Object.entries(result.output.probabilities ?? {}).sort((a, b) => b[1] - a[1]);
  const deltas = typeof result.delta === "object" ? result.delta : {};
  return (
    <div className="space-y-3">
      <p className="text-sm text-muted-700">Most likely {config.target}</p>
      <p data-testid="outcome-value" className="text-4xl font-semibold text-primary-900">
        {result.output.predicted_class}
      </p>
      {result.output.likely_set && result.output.likely_set.length > 0 && (
        <>
          <p data-testid="likely-set" className="text-sm font-medium text-primary-800">
            Likely outcomes ({typeof config.range_coverage === "number" ? `held the right one for ${Math.round(config.range_coverage * 100)}% of unseen rows` : "aims for 9 in 10 times"}): {result.output.likely_set.join(", ")}
          </p>
          <Assumption show={timeValidated} />
        </>
      )}
      <ul aria-label="Chance of each outcome" className="space-y-2">
        {probs.map(([cls, p]) => {
          const d = deltas[cls] ?? 0;
          return (
            <li key={cls} className="space-y-1">
              <div className="flex items-baseline justify-between text-sm">
                <span className="font-medium text-primary-900">{cls}</span>
                <span className="tabular-nums text-primary-900">
                  {probabilityText(p)}
                  {Math.abs(d) >= 0.0005 && <span className="ml-2 text-xs text-muted-700">{`${d > 0 ? "+" : "−"}${Math.round(Math.abs(d) * 1000) / 10} pts`}</span>}
                </span>
              </div>
              <div className="h-2 rounded-full bg-frost" aria-hidden="true">
                <div className="h-2 rounded-full bg-primary" style={{ width: `${Math.max(0, Math.min(1, p)) * 100}%` }} />
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function FormulaKpis({ result, directions }: { result: SimulateResult; directions: Record<string, KpiDirection> }) {
  const kpis: FormulaKpiOut[] = result.output.kpis ?? [];
  if (kpis.length === 0) return <p className="text-sm text-muted-700">Move a slider to see how your KPIs would change.</p>;
  return (
    <ul aria-label="KPIs after the change" className="space-y-3">
      {kpis.map((k) => {
        const d = k.delta ?? 0;
        return (
          <li key={k.id} className="rounded-xl border border-frost bg-frost-light/40 p-3">
            <p className="text-xs font-medium text-muted-700">{k.label}</p>
            <p className="text-2xl font-semibold tabular-nums text-primary-900">{formatValue(k.value, k.unit)}</p>
            <Delta delta={d} unit={k.unit} tone={deltaTone(directions[k.id] ?? "neutral", d)} from={k.baseline_value} to={k.value} />
          </li>
        );
      })}
    </ul>
  );
}

interface Props {
  config: WhatIfConfig;
  result: SimulateResult | undefined;
  loading: boolean;
  /** The backend's message when it rejected the inputs (400), shown instead of a result. */
  error: string | null;
  directions: Record<string, KpiDirection>;
  /** The model was tested on later periods than it learned from, so its ranges assume the future looks like the past. */
  timeValidated?: boolean;
}

const sentence = (n: string) => (/[.!?]$/.test(n) ? n : `${n}.`);

/** Cautions the user must not miss (weak model, possible leakage) and the plain notes, each said once. */
function noteLines(config: WhatIfConfig, result: SimulateResult | undefined): { cautions: string[]; danger: boolean; notes: string[] } {
  const leak = leakageBannerText({ suspiciously_good: !!config.suspiciously_good, leakage_warning: config.leakage_warning ?? null });
  const unique = (xs: (string | null)[]) => [...new Set(xs.filter((l): l is string => !!l))];
  return {
    cautions: unique([config.weak_model ? WEAK_MODEL_TEXT : null, leak ? [leak, config.leakage_warning?.reason].filter((s): s is string => !!s).map(sentence).join(" ") : null]),
    danger: !!config.weak_model,
    notes: unique([config.warning ?? null, config.mode === "model" ? config.model_note ?? null : null, ...(result?.warnings ?? []).map(warningText)]),
  };
}

export function OutcomePanel({ config, result, loading, error, directions, timeValidated = false }: Props) {
  const { cautions, danger, notes } = noteLines(config, result);
  return (
    <div className="space-y-4">
      {(cautions.length > 0 || notes.length > 0) && (
        <p data-testid="outcome-note" className="flex items-start gap-2 text-xs text-muted-700">
          <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>
            {cautions.length > 0 && (
              <span role="alert" data-testid="outcome-caution" className={`font-medium ${danger ? "text-danger" : "text-warning"}`}>
                {cautions.map(sentence).join(" ")}{" "}
              </span>
            )}
            {notes.map(sentence).join(" ")}
          </span>
        </p>
      )}
      {error && (
        <p role="alert" className="rounded-xl border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger">
          {error}
        </p>
      )}
      <div className={`transition-opacity ${loading && result ? "opacity-60" : ""}`} aria-busy={loading}>
        {!result ? (
          <p className="text-sm text-muted-700">{loading ? "Calculating…" : "No estimate yet."}</p>
        ) : config.mode === "formula" ? (
          <FormulaKpis result={result} directions={directions} />
        ) : config.task === "classification" ? (
          <Classification config={config} result={result} timeValidated={timeValidated} />
        ) : (
          <Regression config={config} result={result} timeValidated={timeValidated} />
        )}
      </div>
      <p className="border-t border-frost pt-3 text-xs text-muted-700">{whatIfDisclaimer(config)}</p>
    </div>
  );
}
