import { ChartRenderer } from "../charts/ChartRenderer";
import { KpiGrid } from "../kpis/KpiGrid";
import { EmptyState } from "../ui/EmptyState";
import { StageWarnings } from "./StageWarnings";
import type { ChartSpec } from "../../lib/charts";
import { granularityAdverb, isAvailable, roleLabel } from "../../lib/kpis";
import type { Kpi, KpisPayload } from "../../lib/kpis";

/** A KPI's per-group values as a bar chart. Sorted by value, so the order says nothing about "best". */
function breakdownSpec(kpi: Kpi): ChartSpec | null {
  const items = kpi.group?.items ?? [];
  if (!kpi.group || items.length < 2) return null;
  return {
    id: `kpi_group_${kpi.id}`,
    type: "hbar",
    title: `${kpi.label} by ${roleLabel(kpi.group.by)}`,
    subtitle: "Highest values first",
    series: [{ key: "value", label: kpi.label }],
    data: items.map((i) => ({ label: i.label, value: i.value })),
    unit: kpi.unit,
  };
}

export function KpisTab({ payload, datasetId }: { payload: KpisPayload; datasetId?: string }) {
  if (payload.kpis.length === 0) {
    return <EmptyState title="No KPIs for this niche" description="The selected niches don't define any KPIs yet." />;
  }
  const breakdowns = payload.kpis.filter(isAvailable).map(breakdownSpec).filter((s): s is ChartSpec => s !== null);
  return (
    <div className="space-y-8">
      <StageWarnings warnings={payload.warnings} />
      <div className="space-y-1">
        <p className="text-sm text-muted-700">
          {payload.time_column
            ? `${granularityAdverb(payload.granularity)}, based on ${payload.time_column}. Arrows compare the two latest complete periods.`
            : "No usable date column, so changes over time aren't shown."}
        </p>
        {payload.excluded_dates > 0 && (
          <p className="text-sm text-muted-700">
            {`${payload.excluded_dates.toLocaleString()} ${payload.excluded_dates === 1 ? "date" : "dates"} outside the valid range ${payload.excluded_dates === 1 ? "was" : "were"} ignored.`}
          </p>
        )}
      </div>
      <KpiGrid kpis={payload.kpis} datasetId={datasetId} />
      {breakdowns.length > 0 && (
        <section aria-labelledby="kpi-breakdowns" className="space-y-3">
          <h2 id="kpi-breakdowns" className="text-sm font-semibold text-primary-900">Breakdowns</h2>
          <div className="grid gap-4 lg:grid-cols-2">
            {breakdowns.map((spec) => (
              <ChartRenderer key={spec.id} spec={spec} />
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
