import { ArrowRight } from "lucide-react";
import { isAvailable } from "../../lib/kpis";
import type { Kpi } from "../../lib/kpis";
import { KpiCard } from "../kpis/KpiCard";

const STRIP_SIZE = 4;

/** The first four available KPIs in template order, with a link to the full list. */
export function KpiStrip({ kpis, onOpen }: { kpis: Kpi[]; onOpen: () => void }) {
  const top = kpis.filter(isAvailable).slice(0, STRIP_SIZE);
  if (top.length === 0) return null;
  return (
    <section aria-label="Key metrics" className="space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold text-primary-900">Key metrics</h2>
        <button
          type="button"
          onClick={onOpen}
          className="inline-flex items-center gap-1 text-sm font-medium text-primary-700 hover:text-primary-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-300"
        >
          View all KPIs <ArrowRight className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {top.map((k) => (
          <KpiCard key={k.id} kpi={k} variant="compact" />
        ))}
      </div>
    </section>
  );
}
