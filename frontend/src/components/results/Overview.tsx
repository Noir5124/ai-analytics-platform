import type { Kpi } from "../../lib/kpis";
import type { CleaningPayload, QualityPayload } from "../../lib/results";
import { EmptyState } from "../ui/EmptyState";
import { CleaningSummary } from "./CleaningSummary";
import { KpiStrip } from "./KpiStrip";
import { OverviewTiles } from "./OverviewTiles";
import { ScoreCard } from "./ScoreCard";
import { TopIssues } from "./TopIssues";

export type OverviewTab = "quality" | "cleaning" | "kpis";

const n = (v: number) => v.toLocaleString();

export function Overview({
  quality,
  cleaning,
  kpis = null,
  onOpenTab,
}: {
  quality: QualityPayload | null;
  cleaning: CleaningPayload | null;
  kpis?: Kpi[] | null;
  onOpenTab: (tab: OverviewTab) => void;
}) {
  if (!quality && !cleaning && !kpis?.length) {
    return <EmptyState title="No results yet" description="Neither cleaning nor quality results are available for this run." />;
  }
  const summary = cleaning?.summary ?? {};
  const imputed = (summary.impute_median ?? 0) + (summary.impute_mode ?? 0);
  const dropped = cleaning?.dropped_columns.length ?? 0;
  const note = [
    ...(imputed > 0 ? [`Includes ${n(imputed)} imputed values`] : []),
    ...(dropped > 0 ? [`${n(dropped)} ${dropped === 1 ? "column" : "columns"} dropped`] : []),
  ];
  return (
    <div className="space-y-6">
      {kpis && <KpiStrip kpis={kpis} onOpen={() => onOpenTab("kpis")} />}
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="lg:col-span-7">
          <ScoreCard quality={quality} note={note} />
        </div>
        <div className="lg:col-span-5">
          <OverviewTiles cleaning={cleaning} />
        </div>
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <CleaningSummary cleaning={cleaning} onOpen={() => onOpenTab("cleaning")} />
        <TopIssues quality={quality} onOpen={() => onOpenTab("quality")} />
      </div>
    </div>
  );
}
