import { useState } from "react";
import { ChartRenderer } from "../charts/ChartRenderer";
import { EmptyState } from "../ui/EmptyState";
import { ANALYTICS_FEATURES, getAnalytics } from "../../lib/charts";
import type { AnalyticsPayload, ChartSpec } from "../../lib/charts";
import { formatValue } from "../../lib/format";
import { granularityAdverb } from "../../lib/kpis";
import { StageWarnings } from "./StageWarnings";

const DISTRIBUTION_CHARTS_SHOWN = 4;

interface Pair {
  x: string;
  y: string;
  r: number;
  n: number;
}

const str = (v: unknown): string | null => (typeof v === "string" && v ? v : null);

/** Short plain-language lines drawn only from the computed summary. */
function notes(id: string, summary: Record<string, unknown>): string[] {
  const out: string[] = [];
  if (id === "trends") {
    const col = str(summary.time_column);
    if (col) out.push(`${granularityAdverb(str(summary.granularity))}, based on ${col}.`);
    if (summary.truncated) out.push(`Only the most recent periods are shown (${String(summary.total_periods)} in the data).`);
    if (summary.first_period_partial) out.push(`The first period (${str(summary.first_period) ?? ""}) is incomplete.`);
    if (summary.last_period_partial) out.push(`The last period (${str(summary.last_period) ?? ""}) is incomplete.`);
    const ignored = Number(summary.excluded_dates ?? 0);
    if (ignored > 0) out.push(`${ignored.toLocaleString()} ${ignored === 1 ? "date" : "dates"} outside the valid range ${ignored === 1 ? "was" : "were"} ignored.`);
  }
  if (id === "segments" || id === "top_bottom") {
    const measure = str(summary.measure);
    if (measure) out.push(`${summary.aggregation === "sum" ? "Totals" : "Averages"} of ${measure}.`);
  }
  if (id === "correlations" && Array.isArray(summary.pairs) && summary.pairs.length > 0) {
    const pairs = summary.pairs as Pair[];
    out.push(
      `Strongest relationships: ${pairs
        .slice(0, 3)
        .map((p) => `${p.x} and ${p.y} (r = ${formatValue(p.r, "ratio")})`)
        .join("; ")}.`,
    );
  }
  return out;
}

/** Chart grid; `limit` shows the first few charts with a button for the rest. */
function ChartGrid({ charts, limit }: { charts: ChartSpec[]; limit?: number }) {
  const [all, setAll] = useState(false);
  const shown = limit !== undefined && !all ? charts.slice(0, limit) : charts;
  const hidden = charts.length - shown.length;
  return (
    <>
      <div className="grid gap-4 lg:grid-cols-2">
        {shown.map((spec) => (
          <div key={spec.id} className={spec.type === "heatmap" ? "min-w-0 lg:col-span-2" : "min-w-0"}>
            <ChartRenderer spec={spec} />
          </div>
        ))}
      </div>
      {hidden > 0 && (
        <button
          type="button"
          onClick={() => setAll(true)}
          className="text-sm font-medium text-primary-700 hover:text-primary-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-300"
        >
          Show {hidden} more
        </button>
      )}
    </>
  );
}

const scrollTo = (id: string) => document.getElementById(id)?.scrollIntoView?.({ behavior: "smooth", block: "start" });

export function AnalyticsTab({ results }: { results: Record<string, unknown> }) {
  const all = ANALYTICS_FEATURES.map((f) => ({ ...f, payload: getAnalytics(results, f.id) }));
  const sections = all.filter(
    (s): s is typeof s & { payload: AnalyticsPayload } => s.payload !== null && s.payload.charts.some((c) => c.data?.length > 0),
  );
  const warnings = [...new Set(all.flatMap((s) => s.payload?.warnings ?? []))];
  if (sections.length === 0) {
    return (
      <EmptyState
        title="No charts to show"
        description="The selected analyses found nothing chartable in this data, for example no date column for trends."
      />
    );
  }
  return (
    <div className="space-y-8">
      <StageWarnings warnings={warnings} />
      <nav aria-label="Analytics sections" className="flex flex-wrap gap-2">
        {sections.map((s) => (
          <button
            key={s.id}
            type="button"
            onClick={() => scrollTo(`analytics-${s.id}`)}
            className="rounded-full border border-frost bg-white px-3 py-1 text-xs font-medium text-primary-700 transition-colors hover:border-primary-300 hover:bg-primary-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-300"
          >
            {s.label}
          </button>
        ))}
      </nav>
      {sections.map((s) => {
        const lines = notes(s.id, s.payload.summary);
        return (
          <section key={s.id} id={`analytics-${s.id}`} aria-labelledby={`analytics-${s.id}-title`} className="scroll-mt-4 space-y-3">
            <div className="space-y-1">
              <h2 id={`analytics-${s.id}-title`} className="text-base font-semibold text-primary-900">{s.label}</h2>
              {lines.map((l) => (
                <p key={l} className="text-sm text-muted-700">{l}</p>
              ))}
            </div>
            <ChartGrid charts={s.payload.charts} limit={s.id === "distributions" ? DISTRIBUTION_CHARTS_SHOWN : undefined} />
          </section>
        );
      })}
    </div>
  );
}
