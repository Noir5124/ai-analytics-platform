import type { CleaningPayload, QualityPayload } from "../../lib/results";
import { Card } from "../ui/Card";
import { EmptyState } from "../ui/EmptyState";
import { QualityGauge } from "./QualityGauge";

function StatTile({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <Card className="p-4">
      <p className="text-xs font-medium uppercase tracking-wide text-muted-700">{label}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums text-primary-900">{value}</p>
      {hint && <p className="mt-0.5 text-xs text-muted-700">{hint}</p>}
    </Card>
  );
}

const n = (v: number) => v.toLocaleString();

export function Overview({ quality, cleaning }: { quality: QualityPayload | null; cleaning: CleaningPayload | null }) {
  if (!quality && !cleaning) {
    return <EmptyState title="No results yet" description="Neither cleaning nor quality results are available for this run." />;
  }
  const summary = cleaning?.summary ?? {};
  const imputed = (summary.impute_median ?? 0) + (summary.impute_mode ?? 0);
  return (
    <div className="grid gap-6 lg:grid-cols-[280px_1fr]">
      <Card className="flex flex-col items-center gap-2">
        <h2 className="self-start text-sm font-semibold text-primary-900">Data quality score</h2>
        {quality ? <QualityGauge score={quality.after.overall} delta={quality.delta} /> : <p className="py-12 text-sm text-muted-700">Not available</p>}
        {quality && imputed > 0 && (
          <p className="text-center text-xs text-muted-700">
            Includes {n(imputed)} imputed values · before cleaning: {quality.before.overall === null ? "not enough data" : quality.before.overall.toFixed(1)}
          </p>
        )}
      </Card>
      {cleaning ? (
        <div className="grid content-start gap-4 sm:grid-cols-2 xl:grid-cols-3">
          <StatTile label="Rows" value={`${n(cleaning.rows_before)} → ${n(cleaning.rows_after)}`} />
          <StatTile label="Columns" value={`${n(cleaning.cols_before)} → ${n(cleaning.cols_after)}`} />
          <StatTile label="Duplicates removed" value={n(summary.drop_duplicates ?? 0)} />
          <StatTile label="Values imputed" value={n(imputed)} />
          <StatTile label="Outliers flagged" value={n(summary.flag_outliers ?? 0)} hint="Flagged, never removed" />
        </div>
      ) : (
        <p className="text-sm text-muted-700">Cleaning results are not available.</p>
      )}
    </div>
  );
}
