import { AlertTriangle, Info } from "lucide-react";
import type { ReactNode } from "react";
import type { ChartSpec } from "../../lib/charts";
import {
  baselineRow,
  bestRow,
  confusionInsight,
  fitBanners,
  forecastInsight,
  formatMetric,
  formatStat,
  getForecast,
  getPrediction,
  headline,
  holdoutText,
  imbalanceNote,
  importanceInsight,
  leakageBannerText,
  learningCurveChart,
  logScaleNote,
  METRIC_HELP,
  metricName,
  metricsFor,
  predictionInsights,
  scatterInsight,
  seasonalNote,
  skewedR2Note,
  taskLabel,
  WEAK_MODEL_TEXT,
} from "../../lib/predictions";
import type { ForecastPayload, PredictionPayload } from "../../lib/predictions";
import { ChartCard } from "../charts/ChartCard";
import { ChartRenderer } from "../charts/ChartRenderer";
import { Badge } from "../ui/Badge";
import { Card } from "../ui/Card";
import { EmptyState } from "../ui/EmptyState";
import { ErrorBoundary } from "../ui/ErrorBoundary";
import { ConfusionMatrix } from "./ConfusionMatrix";
import { ForecastChart } from "./ForecastChart";
import { LearningCurveChart } from "./LearningCurveChart";
import { ModelLeaderboard } from "./ModelLeaderboard";
import { StageWarnings } from "./StageWarnings";

function Banner({ tone, children }: { tone: "danger" | "warning" | "info"; children: ReactNode }) {
  const styles = {
    danger: "border-danger/40 bg-danger/10 text-danger",
    warning: "border-warning/40 bg-warning/10 text-warning",
    info: "border-primary-200 bg-primary-50 text-primary-700",
  }[tone];
  const Icon = tone === "info" ? Info : AlertTriangle;
  return (
    <div role={tone === "info" ? "status" : "alert"} className={`flex items-start gap-2 rounded-xl border px-4 py-3 text-sm font-medium ${styles}`}>
      <Icon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      <div className="space-y-0.5">{children}</div>
    </div>
  );
}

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

function ModelCard({ prediction }: { prediction: PredictionPayload }) {
  const leak = leakageBannerText(prediction);
  const insights = predictionInsights(prediction);
  const fitNotes = fitBanners(prediction);
  const r2Note = skewedR2Note(prediction);
  return (
    <Card className="space-y-5">
      <header className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-primary-900">What we can predict: {prediction.target}</h2>
          <p className="text-xs text-muted-700">{taskLabel(prediction.task)}</p>
        </div>
        <Badge tone="neutral">Estimate, not a guarantee</Badge>
      </header>

      {prediction.weak_model && <Banner tone="danger">{WEAK_MODEL_TEXT}</Banner>}
      {leak && (
        <Banner tone="warning">
          <p>{leak}</p>
          {prediction.leakage_warning?.reason && <p className="font-normal">{prediction.leakage_warning.reason}</p>}
        </Banner>
      )}

      {fitNotes.map((b) => (
        <Banner key={b.text} tone={b.tone}>
          {b.text}
        </Banner>
      ))}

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
      </section>
      <Notes prediction={prediction} />
    </Card>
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

function ForecastCard({ forecast }: { forecast: ForecastPayload }) {
  const spec: ChartSpec = { ...forecast.chart, insight: forecastInsight(forecast) ?? undefined };
  const notes = [holdoutText(forecast), seasonalNote(forecast)];
  if (forecast.partial_period_excluded) notes.push("The latest period is incomplete, so it was left out of the forecast.");
  if (forecast.interpolated_periods?.length) notes.push(`${forecast.interpolated_periods.length} periods with no data were filled in by straight-line interpolation.`);
  return (
    <div className="space-y-3">
      <ErrorBoundary fallback={<p className="text-sm text-muted-700">The forecast chart couldn&apos;t be displayed.</p>}>
        <ChartCard spec={spec}>
          <ForecastChart spec={spec} />
        </ChartCard>
      </ErrorBoundary>
      <ul className="space-y-1 text-xs text-muted-700">
        {notes.map((n) => (
          <li key={n}>{n}</li>
        ))}
        <li>Forecasts are estimates: the shaded bands show where the real value is likely to fall.</li>
      </ul>
    </div>
  );
}

export function PredictionsTab({ results, features }: { results: Record<string, unknown>; features?: string[] }) {
  const prediction = getPrediction(results);
  const forecast = getForecast(results);
  const wantPrediction = features ? features.includes("prediction") : prediction !== null;
  const wantForecast = features ? features.includes("forecast") : forecast !== null;
  const warnings = [
    ...new Set([
      ...((results.prediction as { warnings?: string[] } | undefined)?.warnings ?? []),
      ...((results.forecast as { warnings?: string[] } | undefined)?.warnings ?? []),
    ]),
  ];
  return (
    <div className="space-y-8">
      <StageWarnings warnings={warnings} />
      {wantPrediction && (
        <section aria-labelledby="prediction-title" className="space-y-4">
          <h2 id="prediction-title" className="sr-only">
            Prediction
          </h2>
          {prediction ? (
            <>
              <ModelCard prediction={prediction} />
              <PredictionCharts prediction={prediction} />
              <NotUsed prediction={prediction} />
            </>
          ) : (
            <EmptyState title="Prediction not available" description="The prediction step did not produce a model for this run. Check the notes about this run for the reason." />
          )}
        </section>
      )}
      {wantForecast && (
        <section aria-labelledby="forecast-title" className="space-y-3">
          <h2 id="forecast-title" className="text-base font-semibold text-primary-900">
            Forecast
          </h2>
          {forecast?.status === "ok" ? (
            <ForecastCard forecast={forecast} />
          ) : (
            <EmptyState title="No forecast for this run" description={forecast?.reason ?? "The forecast step did not produce results."} />
          )}
        </section>
      )}
      {!wantPrediction && !wantForecast && <EmptyState title="No predictions in this run" description="Run the analysis again with Prediction or Forecast selected." />}
    </div>
  );
}
