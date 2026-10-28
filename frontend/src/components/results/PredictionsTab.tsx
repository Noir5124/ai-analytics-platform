import { AlertTriangle, Info } from "lucide-react";
import type { ReactNode } from "react";
import type { ChartSpec } from "../../lib/charts";
import {
  fitBanners, forecastInsight, forecastMethodNotes, getForecast, getPrediction, holdoutText, leakageBannerText, seasonalNote, WEAK_MODEL_TEXT,
} from "../../lib/predictions";
import type { ForecastPayload, PredictionPayload } from "../../lib/predictions";
import { ChartCard } from "../charts/ChartCard";
import { EmptyState } from "../ui/EmptyState";
import { ErrorBoundary } from "../ui/ErrorBoundary";
import { AnswerCard } from "./AnswerCard";
import { DriverSentences } from "./DriverSentences";
import { ForecastChart } from "./ForecastChart";
import { HowWeKnow } from "./HowWeKnow";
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

/** Warnings that change how far the answer can be trusted, shown right under it. */
function CautionBanners({ prediction }: { prediction: PredictionPayload }) {
  const leak = leakageBannerText(prediction);
  return (
    <>
      {prediction.weak_model && <Banner tone="danger">{WEAK_MODEL_TEXT}</Banner>}
      {leak && (
        <Banner tone="warning">
          <p>{leak}</p>
          {prediction.leakage_warning?.reason && <p className="font-normal">{prediction.leakage_warning.reason}</p>}
        </Banner>
      )}
      {fitBanners(prediction).map((b) => (
        <Banner key={b.text} tone={b.tone}>
          {b.text}
        </Banner>
      ))}
    </>
  );
}

function ForecastCard({ forecast }: { forecast: ForecastPayload }) {
  const spec: ChartSpec = { ...forecast.chart, insight: forecastInsight(forecast) ?? undefined };
  const notes = [...forecastMethodNotes(forecast), holdoutText(forecast), seasonalNote(forecast)];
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
              <AnswerCard prediction={prediction} />
              <CautionBanners prediction={prediction} />
              <DriverSentences prediction={prediction} />
              <HowWeKnow prediction={prediction} />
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
