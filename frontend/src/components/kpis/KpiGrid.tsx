import { ChevronDown } from "lucide-react";
import { useState } from "react";
import { isAvailable } from "../../lib/kpis";
import type { Kpi } from "../../lib/kpis";
import { KpiCard } from "./KpiCard";

const GRID = "grid gap-4 sm:grid-cols-2 lg:grid-cols-3";

export function KpiGrid({ kpis, datasetId }: { kpis: Kpi[]; datasetId?: string }) {
  const [showMissing, setShowMissing] = useState(false);
  const available = kpis.filter(isAvailable);
  const missing = kpis.filter((k) => !isAvailable(k));
  return (
    <div className="space-y-4">
      {available.length > 0 && (
        <div className={GRID}>
          {available.map((k) => (
            <KpiCard key={k.id} kpi={k} datasetId={datasetId} />
          ))}
        </div>
      )}
      {missing.length > 0 && (
        <div>
          <button
            type="button"
            aria-expanded={showMissing}
            onClick={() => setShowMissing((s) => !s)}
            className="inline-flex items-center gap-1.5 text-sm font-medium text-muted-700 hover:text-primary-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-300"
          >
            <ChevronDown className={`h-4 w-4 transition-transform ${showMissing ? "rotate-180" : ""}`} aria-hidden="true" />
            {missing.length} {missing.length === 1 ? "KPI" : "KPIs"} not available
          </button>
          {showMissing && (
            <div className={`${GRID} mt-3`}>
              {missing.map((k) => (
                <KpiCard key={k.id} kpi={k} datasetId={datasetId} />
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
