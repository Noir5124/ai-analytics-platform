import { useEffect, useRef } from "react";
import type { KeyboardEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ANALYTICS_FEATURES, getAnalytics } from "../../lib/charts";
import { getKpis } from "../../lib/kpis";
import { getForecast, getPrediction } from "../../lib/predictions";
import { getWhatIf } from "../../lib/whatif";
import { getCleaning, getQuality } from "../../lib/results";
import { Button } from "../ui/Button";
import { Card } from "../ui/Card";
import { EmptyState } from "../ui/EmptyState";
import { ErrorBoundary } from "../ui/ErrorBoundary";
import { CleaningReport } from "./CleaningReport";
import { AnalyticsTab } from "./AnalyticsTab";
import { KpisTab } from "./KpisTab";
import { Overview } from "./Overview";
import { QualityDimensions } from "./QualityDimensions";
import { WhatIfTab } from "../whatif/WhatIfTab";
import { PredictionsTab } from "./PredictionsTab";
import { QualityIssuesTable } from "./QualityIssuesTable";

const ALL_TABS = [
  { id: "overview", label: "Overview" },
  { id: "kpis", label: "KPIs" },
  { id: "analytics", label: "Analytics" },
  { id: "predictions", label: "Predictions" },
  { id: "whatif", label: "What-if" },
  { id: "quality", label: "Data Quality" },
  { id: "cleaning", label: "Cleaning Report" },
] as const;
type TabId = (typeof ALL_TABS)[number]["id"];

const panelError = (
  <EmptyState
    title="This tab couldn't be displayed"
    description="Something went wrong while drawing these results."
    action={
      <Button variant="secondary" onClick={() => window.location.reload()}>
        Reload
      </Button>
    }
  />
);

const ANALYTICS_IDS: string[] = ANALYTICS_FEATURES.map((f) => f.id);

interface Props {
  results: Record<string, unknown>;
  /** Features the run selected. Without it, tabs follow whatever the results contain. */
  features?: string[];
  datasetId?: string;
  /** Needed by the What-if tab, which talks to the run's simulator. */
  runId?: string;
  onTabsChange?: (tabs: { id: string; label: string }[]) => void;
}

export function ResultsTabs({ results, features, datasetId, runId, onTabsChange }: Props) {
  const [params, setParams] = useSearchParams();
  const kpis = getKpis(results);
  const included: Record<TabId, boolean> = {
    overview: true,
    quality: true,
    cleaning: true,
    kpis: features ? features.includes("kpis") : kpis !== null,
    predictions: features ? features.some((f) => f === "prediction" || f === "forecast") : getPrediction(results) !== null || getForecast(results) !== null,
    whatif: features ? features.includes("whatif") : getWhatIf(results) !== null,
    analytics: features ? features.some((f) => ANALYTICS_IDS.includes(f)) : ANALYTICS_IDS.some((id) => getAnalytics(results, id) !== null),
  };
  const TABS = ALL_TABS.filter((t) => included[t.id]);
  const tabKey = TABS.map((t) => t.id).join(",");
  useEffect(() => {
    onTabsChange?.(TABS.map((t) => ({ id: t.id, label: t.label })));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tabKey, onTabsChange]);
  const requested = params.get("tab");
  const active: TabId = ALL_TABS.some((t) => t.id === requested) ? (requested as TabId) : "overview";
  const activeVisible = included[active];
  const refs = useRef<Record<string, HTMLButtonElement | null>>({});
  const quality = getQuality(results);
  const cleaning = getCleaning(results);

  const select = (id: string) => setParams({ tab: id }, { replace: true });
  const onKey = (e: KeyboardEvent, i: number) => {
    const step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!step) return;
    e.preventDefault();
    const next = TABS[(i + step + TABS.length) % TABS.length];
    select(next.id);
    refs.current[next.id]?.focus();
  };

  return (
    <div className="space-y-6">
      <div role="tablist" aria-label="Results" className="sticky top-14 z-10 -mx-1 flex gap-1 overflow-x-auto border-b border-line bg-canvas/80 px-1 backdrop-blur">
        {TABS.map((t, i) => {
          const selected = t.id === active;
          return (
            <button
              key={t.id}
              ref={(el) => {
                refs.current[t.id] = el;
              }}
              id={`tab-${t.id}`}
              role="tab"
              type="button"
              aria-selected={selected}
              aria-controls={`panel-${t.id}`}
              tabIndex={selected || (!activeVisible && i === 0) ? 0 : -1}
              onClick={() => select(t.id)}
              onKeyDown={(e) => onKey(e, i)}
              className={`-mb-px shrink-0 whitespace-nowrap border-b-2 px-4 py-2 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                selected ? "border-primary text-primary" : "border-transparent text-ink-2 hover:text-ink"
              }`}
            >
              {t.label}
            </button>
          );
        })}
      </div>

      <div role="tabpanel" id={`panel-${active}`} aria-labelledby={activeVisible ? `tab-${active}` : undefined} tabIndex={0} className="focus-visible:outline-none">
        <ErrorBoundary key={active} fallback={panelError}>
        {!activeVisible && (
          <EmptyState
            title={`This run didn't include ${active === "kpis" ? "KPIs" : active === "predictions" ? "predictions" : active === "whatif" ? "the what-if simulator" : "analytics"}`}
            description="Run the analysis again with it selected to see these results."
            action={
              datasetId ? (
                <Link to={`/datasets/${datasetId}/analyze`}>
                  <Button variant="secondary">Run again</Button>
                </Link>
              ) : undefined
            }
          />
        )}
        {active === "overview" && <Overview quality={quality} cleaning={cleaning} kpis={kpis?.kpis ?? null} onOpenTab={select} />}
        {active === "kpis" &&
          activeVisible &&
          (kpis ? (
            <KpisTab payload={kpis} datasetId={datasetId} />
          ) : (
            <EmptyState title="KPIs not available" description="The KPI step did not produce results for this run." />
          ))}
        {active === "analytics" && activeVisible && <AnalyticsTab results={results} />}
        {active === "predictions" && activeVisible && <PredictionsTab results={results} features={features} />}
        {active === "whatif" && activeVisible &&
          (runId ? <WhatIfTab runId={runId} results={results} /> : <EmptyState title="What-if not available" description="Open this run from its page to use the simulator." />)}
        {active === "quality" &&
          (quality ? (
            <div className="space-y-6">
              <Card accent="quality">
                <h2 className="mb-4 text-sm font-semibold text-ink">Quality by dimension</h2>
                {quality.warnings?.map((w) => (
                  <p key={w} className="mb-3 text-xs text-ink-2">{w}</p>
                ))}
                <QualityDimensions before={quality.before} after={quality.after} />
              </Card>
              <section className="space-y-2">
                <h2 className="text-sm font-semibold text-ink">
                  {quality.after ? "Issues found" : "Issues found in the original data (cleaning failed)"}
                </h2>
                <QualityIssuesTable
                  issues={(quality.after ?? quality.before).issues}
                  emptyMessage={quality.after ? undefined : "No data quality issues were found in the original data."}
                />
              </section>
            </div>
          ) : (
            <EmptyState title="Data quality not available" description="The quality step did not produce results for this run." />
          ))}
        {active === "cleaning" &&
          (cleaning ? (
            <CleaningReport cleaning={cleaning} />
          ) : (
            <EmptyState title="Cleaning report not available" description="The cleaning step did not produce results for this run." />
          ))}
        </ErrorBoundary>
      </div>
    </div>
  );
}
