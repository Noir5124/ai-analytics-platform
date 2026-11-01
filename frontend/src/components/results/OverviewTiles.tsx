import { Columns3, Eraser, Rows3, TriangleAlert } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import type { CleaningPayload } from "../../lib/results";
import { Card } from "../ui/Card";
import type { CardAccent } from "../ui/Card";

const n = (v: number) => v.toLocaleString();
const plural = (c: number, one: string, many: string) => `${n(c)} ${c === 1 ? one : many}`;

const TONE = {
  primary: "bg-primary-soft text-primary",
  success: "bg-success-soft text-success",
  warning: "bg-warning-soft text-warning",
} as const;

function Tile({
  icon: Icon,
  tone,
  label,
  value,
  sub,
  accent,
}: {
  icon: LucideIcon;
  tone: keyof typeof TONE;
  label: string;
  value: string;
  sub: string;
  accent: CardAccent;
}) {
  return (
    <Card accent={accent} className="flex flex-col justify-between gap-3">
      <div className="flex items-center gap-2.5">
        <span className={`flex h-8 w-8 items-center justify-center rounded-lg ${TONE[tone]}`}>
          <Icon className="h-4 w-4" aria-hidden="true" />
        </span>
        <span className="text-sm font-medium text-ink-2">{label}</span>
      </div>
      <div>
        <p className="text-3xl font-semibold tabular-nums text-ink">{value}</p>
        <p className="mt-0.5 text-xs text-ink-2">{sub}</p>
      </div>
    </Card>
  );
}

export function OverviewTiles({ cleaning }: { cleaning: CleaningPayload | null }) {
  if (!cleaning) {
    return (
      <Card accent="operations" className="flex h-full items-center justify-center">
        <p className="text-sm text-ink-2">Cleaning results are not available.</p>
      </Card>
    );
  }
  const s = cleaning.summary;
  const dups = s.drop_duplicates ?? 0;
  const filled = (s.impute_median ?? 0) + (s.impute_mode ?? 0);
  const cells = cleaning.rows_before * cleaning.cols_before;
  const added = cleaning.added_columns.length;
  const dropped = cleaning.dropped_columns.length;
  const colParts = [
    ...(added > 0 ? [`+${plural(added, "flag column", "flag columns")}`] : []),
    ...(dropped > 0 ? [`${n(dropped)} dropped`] : []),
  ];
  const share = cells > 0 ? (filled / cells) * 100 : 0;
  const filledSub = filled > 0 ? `${share < 0.1 ? "<0.1" : share.toFixed(1)}% of cells` : "No missing values filled";

  return (
    <div className="grid h-full grid-cols-1 gap-4 min-[420px]:grid-cols-2 [&>*]:h-full">
      <Tile
        accent="operations"
        icon={Rows3}
        tone="primary"
        label="Rows"
        value={n(cleaning.rows_after)}
        sub={dups > 0 ? `−${plural(dups, "duplicate", "duplicates")}` : "No duplicates"}
      />
      <Tile
        accent="operations"
        icon={Columns3}
        tone="primary"
        label="Columns"
        value={n(cleaning.cols_after)}
        sub={colParts.length > 0 ? colParts.join(" · ") : "No column changes"}
      />
      <Tile accent="operations" icon={Eraser} tone="success" label="Values filled" value={n(filled)} sub={filledSub} />
      <Tile accent="operations" icon={TriangleAlert} tone="warning" label="Outliers flagged" value={n(s.flag_outliers ?? 0)} sub="Flagged, never removed" />
    </div>
  );
}
