import { Info, Layers, Megaphone, ShieldCheck, Truck, Users, Wallet } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useId, useState } from "react";
import { Link } from "react-router-dom";
import { formatValue, formatValueCompact, isCompacted } from "../../lib/format";
import { deltaTone, isAvailable, needsRoleReview, periodName } from "../../lib/kpis";
import type { DeltaTone, Kpi } from "../../lib/kpis";
import { CATEGORY_LABEL, kpiCategory, trendColour } from "../../lib/kpiVisual";
import type { KpiCategory } from "../../lib/kpiVisual";
import { Sparkline } from "./Sparkline";

export type KpiCardVariant = "standard" | "hero" | "compact";

// literal class names so Tailwind can see them
const CATEGORY_STYLE: Record<KpiCategory, { Icon: LucideIcon; chip: string; bar: string }> = {
  money: { Icon: Wallet, chip: "bg-cat-money/10 text-cat-money", bar: "bg-cat-money" },
  operations: { Icon: Truck, chip: "bg-cat-operations/10 text-cat-operations", bar: "bg-cat-operations" },
  quality: { Icon: ShieldCheck, chip: "bg-cat-quality/10 text-cat-quality", bar: "bg-cat-quality" },
  people: { Icon: Users, chip: "bg-cat-people/10 text-cat-people", bar: "bg-cat-people" },
  marketing: { Icon: Megaphone, chip: "bg-cat-marketing/10 text-cat-marketing", bar: "bg-cat-marketing" },
  other: { Icon: Layers, chip: "bg-cat-other/10 text-cat-other", bar: "bg-cat-other" },
};

const TONE_CLASS: Record<DeltaTone, string> = {
  good: "bg-success/15 text-success",
  bad: "bg-danger/15 text-danger",
  neutral: "bg-muted-100 text-muted-700",
};

function Delta({ kpi }: { kpi: Kpi }) {
  if (kpi.skipped_last_period) {
    return <span className="rounded-full bg-muted-100 px-2 py-0.5 text-xs font-medium text-muted-700">latest period has too little data</span>;
  }
  if (kpi.delta === undefined) return null;
  const tone = deltaTone(kpi.direction, kpi.delta);
  const arrow = kpi.delta > 0 ? "▲" : kpi.delta < 0 ? "▼" : "▬";
  // a percentage KPI changes by percentage points; a relative % of a percentage would read as the wrong thing
  const amount =
    kpi.unit === "percent"
      ? `${Math.abs(kpi.delta).toFixed(1)} pts`
      : kpi.delta_pct !== undefined
        ? `${Math.abs(kpi.delta_pct).toFixed(1)}%`
        : formatValue(Math.abs(kpi.delta), kpi.unit);
  const [earlier, later] = kpi.delta_periods ?? [];
  return (
    <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
      <span
        data-testid="kpi-delta"
        data-tone={tone}
        className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium tabular-nums ${TONE_CLASS[tone]}`}
      >
        <span aria-hidden="true">{arrow}</span>
        {amount}
        {earlier && later && <span className="font-normal">{` ${periodName(later)} vs ${periodName(earlier)}`}</span>}
        <span className="sr-only">{kpi.delta > 0 ? " increase" : kpi.delta < 0 ? " decrease" : " no change"}</span>
      </span>
      {!(earlier && later) && <span className="text-xs text-muted-700">vs previous {kpi.granularity ?? "period"}</span>}
    </span>
  );
}

function HowCalculated({ kpi }: { kpi: Kpi }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <span className="relative" onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}>
      <button
        type="button"
        aria-label={`How ${kpi.label} is calculated`}
        aria-describedby={open ? id : undefined}
        aria-expanded={open}
        onClick={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={(e) => e.key === "Escape" && setOpen(false)}
        className="rounded-full p-1 text-muted-600 hover:text-primary-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-300"
      >
        <Info className="h-3.5 w-3.5" aria-hidden="true" />
      </button>
      {open && (
        <span id={id} role="tooltip" className="absolute right-0 top-full z-20 mt-1 w-64 space-y-1.5 rounded-xl border border-frost bg-white p-3 text-left text-xs font-normal shadow-lg">
          <span className="block font-semibold text-primary-900">How it&apos;s calculated</span>
          <span className="block text-muted-700">{kpi.description}</span>
          <code className="block break-words rounded bg-frost-light px-1.5 py-1 text-primary-800">{kpi.formula}</code>
          {kpi.columns_used && kpi.columns_used.length > 0 && (
            <span className="block text-muted-700">Columns: <span className="font-medium text-primary-900">{kpi.columns_used.join(", ")}</span></span>
          )}
          {kpi.row_count !== undefined && (
            <span className="block text-muted-700">Based on <span className="font-medium text-primary-900">{kpi.row_count.toLocaleString()}</span> rows</span>
          )}
          {kpi.imputed_values !== undefined && kpi.imputed_values > 0 && (
            <span className="block text-muted-700">Includes up to <span className="font-medium text-primary-900">{kpi.imputed_values.toLocaleString()}</span> filled-in values</span>
          )}
          {isCompacted(kpi.value, kpi.unit) && (
            <span className="block text-muted-700">Exact value: <span className="font-medium text-primary-900">{formatValue(kpi.value, kpi.unit)}</span></span>
          )}
          {kpi.target !== undefined && (
            <span className="block text-muted-700">Target: <span className="font-medium text-primary-900">{formatValue(kpi.target, kpi.unit)}</span></span>
          )}
        </span>
      )}
    </span>
  );
}

export function KpiCard({ kpi, datasetId, variant = "standard" }: { kpi: Kpi; datasetId?: string; variant?: KpiCardVariant }) {
  if (!isAvailable(kpi)) {
    return (
      <article aria-label={kpi.label} className="flex min-w-0 flex-col gap-1.5 rounded-xl border border-dashed border-frost-dark bg-frost-light/40 p-5">
        <h3 className="text-xs font-medium text-muted-700">{kpi.label}</h3>
        <p className="text-sm font-medium text-muted-700">Not available</p>
        <p className="text-xs text-muted-700">{kpi.reason ?? "Not enough information to calculate this."}</p>
        {datasetId && needsRoleReview(kpi.reason) && (
          <Link to={`/datasets/${datasetId}/roles`} className="mt-1 text-xs font-medium text-primary-700 hover:text-primary-900 hover:underline">
            Review roles
          </Link>
        )}
      </article>
    );
  }
  const spark = kpi.sparkline && kpi.sparkline.length >= 2 ? kpi.sparkline : null;
  const target = kpi.target_status;
  const category = kpiCategory(kpi);
  const { Icon, chip, bar } = CATEGORY_STYLE[category];
  const hero = variant === "hero";
  return (
    <article
      aria-label={kpi.label}
      data-category={category}
      data-variant={variant}
      className={`relative flex min-w-0 flex-col rounded-xl border border-frost bg-white shadow-sm ${hero ? "gap-3 p-6" : "gap-2 p-5"}`}
    >
      <span aria-hidden="true" className={`absolute inset-x-0 top-0 h-1 rounded-t-xl ${bar}`} />
      <div className="flex items-start justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2">
          <span data-testid="kpi-icon" title={CATEGORY_LABEL[category]} className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-lg ${chip}`}>
            <Icon className="h-4 w-4" aria-hidden="true" />
            <span className="sr-only">{CATEGORY_LABEL[category]}</span>
          </span>
          <h3 className="min-w-0 text-xs font-medium text-muted-700">{kpi.label}</h3>
        </div>
        <HowCalculated kpi={kpi} />
      </div>
      <div className="flex items-center gap-2">
        <p
          data-testid="kpi-value"
          title={isCompacted(kpi.value, kpi.unit) ? formatValue(kpi.value, kpi.unit) : undefined}
          className={`font-semibold tabular-nums text-primary-900 ${hero ? "text-4xl" : "text-2xl"}`}
        >
          {formatValueCompact(kpi.value, kpi.unit)}
        </p>
        {target && (
          <span
            role="img"
            aria-label={target === "on_track" ? "On track" : "Off track"}
            title={`${target === "on_track" ? "On track" : "Off track"} (target ${formatValue(kpi.target, kpi.unit)})`}
            className={`h-2.5 w-2.5 rounded-full ${target === "on_track" ? "bg-success" : "bg-danger"}`}
          />
        )}
      </div>
      <div className="flex min-h-[1.5rem] flex-wrap items-center gap-2">
        <Delta kpi={kpi} />
        {kpi.last_period_partial && (
          <span title="The latest period is incomplete, so it is left out of the change shown and drawn dashed in the trend." className="rounded-full bg-warning/15 px-2 py-0.5 text-xs font-medium text-warning">
            partial period
          </span>
        )}
      </div>
      {spark && (
        <div className="pt-1">
          <Sparkline
            values={spark}
            periods={kpi.period_labels}
            unit={kpi.unit}
            colour={trendColour(kpi)}
            size={variant === "compact" ? "compact" : hero ? "hero" : "standard"}
            partialLast={kpi.last_period_partial === true}
            label={`Trend over the last ${spark.length} ${kpi.granularity ?? "period"}s`}
          />
        </div>
      )}
    </article>
  );
}
