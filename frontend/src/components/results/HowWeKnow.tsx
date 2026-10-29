import { ChevronDown } from "lucide-react";
import { useState } from "react";
import type { ReactNode } from "react";
import { engineNote, nextBestText, rangeCheckText, skippedText, tieText } from "../../lib/answer";
import type { ChartSpec } from "../../lib/charts";
import {
  baselineRow, bestRow, confusionInsight, formatMetric, formatStat, headline, imbalanceNote, importanceInsight, learningCurveChart,
  logScaleNote, METRIC_HELP, metricName, metricsFor, predictionInsights, scatterInsight, skewedR2Note,
} from "../../lib/predictions";
import type { PredictionPayload } from "../../lib/predictions";
import { ChartCard } from "../charts/ChartCard";
import { ChartRenderer } from "../charts/ChartRenderer";
import { Card } from "../ui/Card";
import { ErrorBoundary } from "../ui/ErrorBoundary";
import { ConfusionMatrix } from "./ConfusionMatrix";
import { LearningCurveChart } from "./LearningCurveChart";
import { ModelLeaderboard } from "./ModelLeaderboard";

function MetricTiles({ prediction }: { prediction: PredictionPayload }) {
  const best = bestRow(prediction);
  const base = baselineRow(prediction);
  if (!best) return null;
  const keys = metricsFor(prediction).filter((k) => best.metrics[k]);
  return (
    <dl className={`grid gap-3 ${keys.length >= 4 ? "sm:grid-cols-2 lg:grid-cols-4" : "sm:grid-cols-3"}`}>
      {keys.map((k) => (
        <div key={k} className="rounded-xl border border-frost bg-frost-light/40 p-3" title={`${metricName(k)}: ${METRIC_HELP[k] ?? ""}`}>
          <dt className="text-xs font-semibold text-primary-800">{metricName(k)}</dt>
          <dd className="mt-0.5 text-lg font-semibold tabular-nums text-primary-900">{formatStat(k, best.metrics[k])}</dd>
          {base?.metrics[k] && <dd className="text-xs text-muted-700">Simple guess: {formatMetric(k, base.metrics[k].mean)}</dd>}
          <dd className="mt-1 text-xs text-muted-700">{METRIC_HELP[k]}</dd>
        </div>
      ))}
    </dl>
  );
}

function Notes({ prediction }: { prediction: PredictionPayload }) {
  const lines = [
    `Trained on ${prediction.rows_used.toLocaleString()} rows${prediction.sample_capped ? " (a random sample: the dataset is larger than the model uses)" : ""}.`,
  ];
  const undated = prediction.validation?.kind === "time" ? (prediction.validation.rows_without_time ?? 0) : 0;
  if (undated > 0) {
    const col = prediction.validation?.column;
    lines.push(`${undated.toLocaleString()} rows without ${col ? `an ${col}` : "a date"} were left out (time-ordered testing needs a date).`);
  }
  if (prediction.rows_dropped_imputed)
    lines.push(
      `${prediction.rows_dropped_imputed.toLocaleString()} rows were left out because their ${prediction.target} value was missing before cleaning. Filled-in values are never used as answers to learn from.`,
    );
  const extra = [imbalanceNote(prediction), logScaleNote(prediction)].filter((n): n is string => n !== null);
  lines.push(...extra);
  lines.push("Every score above is measured on rows the model did not see while learning, repeated over 5 rounds.");
  return (
    <ul className="space-y-1 text-xs text-muted-700">
      {lines.map((l) => (
        <li key={l}>{l}</li>
      ))}
    </ul>
  );
}

function PredictionCharts({ prediction }: { prediction: PredictionPayload }) {
  const byId = (id: string) => prediction.charts.find((c) => c.id === id);
  const importance = byId("prediction_importance");
  const scatter = byId("prediction_actual_vs_predicted");
  const confusion = prediction.confusion_matrix;
  const confusionSpec = byId("prediction_confusion");
  const cards: { key: string; node: ReactNode }[] = [];
  if (importance && importance.data.length > 0) {
    const spec: ChartSpec = { ...importance, insight: importanceInsight(prediction) };
    cards.push({ key: spec.id, node: <ChartRenderer spec={spec} /> });
  }
  if (scatter && scatter.data.length > 0) {
    const spec: ChartSpec = { ...scatter, annotations: [{ type: "identity_line" }], insight: scatterInsight(prediction) };
    cards.push({ key: spec.id, node: <ChartRenderer spec={spec} /> });
  }
  if (confusion && confusionSpec) {
    const spec: ChartSpec = { ...confusionSpec, insight: confusionInsight(prediction) };
    cards.push({
      key: spec.id,
      node: (
        <ErrorBoundary fallback={<p className="text-sm text-muted-700">This chart couldn&apos;t be displayed.</p>}>
          <ChartCard spec={spec}>
            <ConfusionMatrix title={spec.title} labels={confusion.labels} counts={confusion.counts} />
          </ChartCard>
        </ErrorBoundary>
      ),
    });
  }
  const curve = prediction.learning_curve;
  if (curve) {
    const spec = learningCurveChart(curve, "Does more data help?");
    cards.push({
      key: spec.id,
      node: (
        <ErrorBoundary fallback={<p className="text-sm text-muted-700">This chart couldn&apos;t be displayed.</p>}>
          <ChartCard spec={spec}>
            <LearningCurveChart spec={spec} />
          </ChartCard>
        </ErrorBoundary>
      ),
    });
  }
  const skipped = !curve && prediction.learning_curve_skipped;
  if (cards.length === 0 && !skipped) return null;
  return (
    <div className="space-y-2">
      <div className="grid gap-4 lg:grid-cols-2">
        {cards.map((c) => (
          <div key={c.key} className="min-w-0">
            {c.node}
          </div>
        ))}
      </div>
      {skipped && <p className="text-xs text-muted-700">Learning curve: {skipped}</p>}
    </div>
  );
}

const isCleaningAdded = (column: string): boolean => column.startsWith("is_outlier_") || column.endsWith("_was_missing");

function ExcludedRow({ column, reason }: { column: string; reason: string }) {
  return (
    <li className="flex items-baseline justify-between gap-4 py-1.5 text-sm">
      <span className="font-medium text-primary-900">{column}</span>
      <span className="text-right text-xs text-muted-700">{reason}</span>
    </li>
  );
}

function NotUsed({ prediction }: { prediction: PredictionPayload }) {
  if (prediction.excluded_features.length === 0) return null;
  const added = prediction.excluded_features.filter((f) => isCleaningAdded(f.column));
  const rest = prediction.excluded_features.filter((f) => !isCleaningAdded(f.column));
  return (
    <Card>
      <h3 className="text-sm font-semibold text-primary-900">Not used as inputs</h3>
      <p className="mb-3 mt-0.5 text-xs text-muted-700">These columns were kept out so the model is not given the answer or noise.</p>
      <ul aria-label="Columns not used" className="divide-y divide-frost/70">
        {rest.map((f) => (
          <ExcludedRow key={f.column} column={f.column} reason={f.reason} />
        ))}
        {added.length > 0 && (
          <li className="py-1.5 text-sm">
            <details>
              <summary className="flex cursor-pointer items-baseline justify-between gap-4">
                <span className="font-medium text-primary-900">Added by cleaning ({added.length})</span>
                <span className="text-right text-xs text-muted-700">Outlier and missing-value flags</span>
              </summary>
              <ul aria-label="Columns added by cleaning" className="mt-1 divide-y divide-frost/70 border-t border-frost/70 pl-3">
                {added.map((f) => (
                  <ExcludedRow key={f.column} column={f.column} reason={f.reason} />
                ))}
              </ul>
            </details>
          </li>
        )}
      </ul>
    </Card>
  );
}

/** Notes about the models that did not run and the computer that ran them. */
function EngineNotes({ prediction }: { prediction: PredictionPayload }) {
  const skipped = prediction.skipped_models ?? [];
  const engine = engineNote(prediction);
  if (skipped.length === 0 && !engine) return null;
  return (
    <ul aria-label="Models not run" className="space-y-1 text-xs text-muted-700">
      {skipped.map((s) => (
        <li key={s.model} data-testid={`skipped-${s.model}`}>
          {skippedText(s)}
        </li>
      ))}
      {engine && <li data-testid="engine-note">{engine}</li>}
    </ul>
  );
}

/** The evidence behind the answer, collapsed by default: scores, every model tried, how they were tested, charts. */
export function HowWeKnow({ prediction }: { prediction: PredictionPayload }) {
  // Charts measure their container on mount; inside a closed <details> that is 0x0 and they stay blank, so they are only
  // mounted once the section is open.
  const [open, setOpen] = useState(false);
  const insights = predictionInsights(prediction);
  const r2Note = skewedR2Note(prediction);
  const tie = tieText(prediction);
  const nextBest = nextBestText(prediction);
  const rangeCheck = rangeCheckText(prediction);
  return (
    <details data-testid="how-we-know" data-charts={open ? "mounted" : "closed"} onToggle={(e) => setOpen(e.currentTarget.open)} className="group rounded-xl border border-frost bg-white shadow-sm">
      <summary className="flex cursor-pointer list-none items-center justify-between gap-3 rounded-xl px-6 py-4 hover:bg-frost-light/40 [&::-webkit-details-marker]:hidden">
        <span>
          <span className="block text-base font-semibold text-primary-900">How we know this</span>
          <span className="block text-xs text-muted-700">Scores on unseen rows, every model we tried, and the checks behind the answer</span>
        </span>
        <ChevronDown className="h-5 w-5 shrink-0 text-primary-600 transition-transform group-open:rotate-180" aria-hidden="true" />
      </summary>
      <div className="space-y-5 border-t border-frost px-6 py-5">
        <p data-testid="model-headline" className="text-lg font-semibold text-primary-900">
          {headline(prediction)}
        </p>
        {r2Note && (
          <p data-testid="r2-note" className="text-sm text-muted-700">
            {r2Note}
          </p>
        )}
        <MetricTiles prediction={prediction} />
        {insights.length > 0 && (
          <ul className="space-y-1.5">
            {insights.map((line) => (
              <li key={line} className="flex items-start gap-2 text-sm font-medium text-primary-800">
                <span aria-hidden="true" className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-primary" />
                {line}
              </li>
            ))}
          </ul>
        )}

        <section aria-labelledby="leaderboard-title" className="space-y-2">
          <h3 id="leaderboard-title" className="text-sm font-semibold text-primary-900">
            Models compared
          </h3>
          <ModelLeaderboard prediction={prediction} />
          {tie && (
            <p data-testid="tie-note" className="text-xs text-muted-700">
              {tie}
            </p>
          )}
          {nextBest && (
            <p data-testid="next-best-note" className="text-xs text-muted-700">
              {nextBest}
            </p>
          )}
          <EngineNotes prediction={prediction} />
        </section>

        {rangeCheck && (
          <p data-testid="range-check" className="text-sm text-muted-700">
            {rangeCheck}
          </p>
        )}

        {open && <PredictionCharts prediction={prediction} />}
        <NotUsed prediction={prediction} />
        <Notes prediction={prediction} />
      </div>
    </details>
  );
}
