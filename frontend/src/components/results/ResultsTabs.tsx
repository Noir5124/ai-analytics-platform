import { useRef } from "react";
import type { KeyboardEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { getCleaning, getQuality } from "../../lib/results";
import { Card } from "../ui/Card";
import { EmptyState } from "../ui/EmptyState";
import { CleaningReport } from "./CleaningReport";
import { Overview } from "./Overview";
import { QualityDimensions } from "./QualityDimensions";
import { QualityIssuesTable } from "./QualityIssuesTable";

const TABS = [
  { id: "overview", label: "Overview" },
  { id: "quality", label: "Data Quality" },
  { id: "cleaning", label: "Cleaning Report" },
] as const;
type TabId = (typeof TABS)[number]["id"];

export function ResultsTabs({ results }: { results: Record<string, unknown> }) {
  const [params, setParams] = useSearchParams();
  const requested = params.get("tab");
  const active: TabId = TABS.some((t) => t.id === requested) ? (requested as TabId) : "overview";
  const refs = useRef<Record<string, HTMLButtonElement | null>>({});
  const quality = getQuality(results);
  const cleaning = getCleaning(results);

  const select = (id: TabId) => setParams({ tab: id }, { replace: true });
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
      <div role="tablist" aria-label="Results" className="flex gap-1 border-b border-frost">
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
              tabIndex={selected ? 0 : -1}
              onClick={() => select(t.id)}
              onKeyDown={(e) => onKey(e, i)}
              className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-300 ${
                selected ? "border-primary text-primary-700" : "border-transparent text-muted-700 hover:text-primary-800"
              }`}
            >
              {t.label}
            </button>
          );
        })}
      </div>

      <div role="tabpanel" id={`panel-${active}`} aria-labelledby={`tab-${active}`} tabIndex={0} className="focus-visible:outline-none">
        {active === "overview" && <Overview quality={quality} cleaning={cleaning} onOpenTab={select} />}
        {active === "quality" &&
          (quality ? (
            <div className="space-y-6">
              <Card>
                <h2 className="mb-4 text-sm font-semibold text-primary-900">Quality by dimension</h2>
                {quality.warnings?.map((w) => (
                  <p key={w} className="mb-3 text-xs text-muted-700">{w}</p>
                ))}
                <QualityDimensions before={quality.before} after={quality.after} />
              </Card>
              <section className="space-y-2">
                <h2 className="text-sm font-semibold text-primary-900">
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
      </div>
    </div>
  );
}
