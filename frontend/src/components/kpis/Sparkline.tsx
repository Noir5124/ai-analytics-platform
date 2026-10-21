import { useId, useState } from "react";
import type { KeyboardEvent, MouseEvent } from "react";
import { formatValueCompact } from "../../lib/format";
import { periodLabelLong } from "../../lib/kpis";
import type { TrendColour } from "../../lib/kpiVisual";

const W = 120;
const H = 40;
const PAD = 3;

export type SparkSize = "compact" | "standard" | "hero";

const HEIGHT: Record<SparkSize, string> = { compact: "h-9", standard: "h-16", hero: "h-24" };
// the colour of the trend; the SVG paints with currentColor
const TEXT: Record<TrendColour, string> = { success: "text-success", danger: "text-danger", primary: "text-primary" };

const toPoints = (pts: (readonly [number, number])[]) => pts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");

interface Props {
  values: number[];
  label: string;
  /** Period labels from the backend, one per value; used in the hover tooltip. */
  periods?: string[];
  unit?: string;
  colour?: TrendColour;
  size?: SparkSize;
  /** The final point is an incomplete period: its segment is drawn dashed and muted. */
  partialLast?: boolean;
}

/** KPI trend: gradient area + line in the trend colour, min/max markers and a per-period hover tooltip. The line is SVG;
 *  markers and the tooltip are HTML overlays so they stay round however the card is stretched. */
export function Sparkline({ values, label, periods, unit, colour = "primary", size = "standard", partialLast = false }: Props) {
  const gradientId = `spark-${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
  const [active, setActive] = useState<number | null>(null);
  if (values.length < 2) return null;
  const last = values.length - 1;
  const complete = partialLast ? values.slice(0, -1) : values;
  const lo = Math.min(...complete);
  const hi = Math.max(...complete);
  const all = { lo: Math.min(...values), hi: Math.max(...values) };
  const span = all.hi - all.lo || 1;
  const x = (i: number) => PAD + (i / last) * (W - 2 * PAD);
  const y = (v: number) => H - PAD - ((v - all.lo) / span) * (H - 2 * PAD);
  const pts = values.map((v, i) => [x(i), y(v)] as const);
  const solid = partialLast && pts.length > 2 ? pts.slice(0, -1) : partialLast ? [] : pts;
  const tail = partialLast ? pts.slice(-2) : [];
  const stroke = { fill: "none", strokeWidth: 2, strokeLinejoin: "round", strokeLinecap: "round", vectorEffect: "non-scaling-stroke" } as const;
  const pct = (i: number) => `${((x(i) / W) * 100).toFixed(2)}%`;
  const top = (i: number) => `${((y(values[i]) / H) * 100).toFixed(2)}%`;
  const showExtremes = size !== "compact" && hi !== lo;
  const minIdx = showExtremes ? values.findIndex((v, i) => v === lo && !(partialLast && i === last)) : -1;
  const maxIdx = showExtremes ? values.findIndex((v, i) => v === hi && !(partialLast && i === last)) : -1;

  const move = (e: MouseEvent<HTMLDivElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    if (box.width === 0) return;
    const ratio = Math.min(1, Math.max(0, (e.clientX - box.left) / box.width));
    setActive(Math.round(ratio * last));
  };
  const key = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === "ArrowRight") setActive((a) => Math.min(last, (a ?? -1) + 1));
    else if (e.key === "ArrowLeft") setActive((a) => Math.max(0, (a ?? 1) - 1));
    else if (e.key === "Escape") setActive(null);
    else return;
    e.preventDefault();
  };
  const tipText =
    active === null
      ? ""
      : `${periods?.[active] ? periodLabelLong(periods[active]) : `Period ${active + 1}`} · ${formatValueCompact(values[active], unit)}${partialLast && active === last ? " (partial)" : ""}`;

  return (
    <div
      role="img"
      aria-label={label}
      tabIndex={0}
      data-testid="sparkline"
      data-colour={colour}
      onMouseMove={move}
      onMouseLeave={() => setActive(null)}
      onFocus={() => setActive((a) => a ?? last)}
      onBlur={() => setActive(null)}
      onKeyDown={key}
      className={`relative w-full rounded-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-300 ${HEIGHT[size]} ${TEXT[colour]}`}
    >
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" aria-hidden="true" className="h-full w-full overflow-visible">
        <defs>
          <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="currentColor" stopOpacity={0.28} />
            <stop offset="100%" stopColor="currentColor" stopOpacity={0.02} />
          </linearGradient>
        </defs>
        <polygon data-testid="spark-area" points={`${PAD},${H} ${toPoints(pts)} ${W - PAD},${H}`} fill={`url(#${gradientId})`} />
        {solid.length >= 2 && <polyline data-testid="spark-solid" points={toPoints(solid)} className="stroke-current" {...stroke} />}
        {tail.length === 2 && <polyline data-testid="spark-partial" points={toPoints(tail)} className="stroke-muted" strokeDasharray="3 3" {...stroke} />}
      </svg>
      {[minIdx, maxIdx].map((i, n) =>
        i >= 0 ? (
          <span
            key={n}
            data-testid={n === 0 ? "spark-min" : "spark-max"}
            aria-hidden="true"
            title={`${n === 0 ? "Lowest" : "Highest"}: ${formatValueCompact(values[i], unit)}`}
            className="absolute h-2 w-2 -translate-x-1/2 -translate-y-1/2 rounded-full border border-white bg-current"
            style={{ left: pct(i), top: top(i) }}
          />
        ) : null,
      )}
      {active !== null && (
        <>
          <span aria-hidden="true" className="pointer-events-none absolute inset-y-0 w-px bg-current opacity-30" style={{ left: pct(active) }} />
          <span aria-hidden="true" className="pointer-events-none absolute h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-white bg-current shadow" style={{ left: pct(active), top: top(active) }} />
          <span
            data-testid="spark-tip"
            role="status"
            className="pointer-events-none absolute -top-8 z-10 -translate-x-1/2 whitespace-nowrap rounded-lg border border-frost bg-white px-2 py-1 text-xs font-medium tabular-nums text-primary-900 shadow-md"
            style={{ left: `clamp(3rem, ${pct(active)}, calc(100% - 3rem))` }}
          >
            {tipText}
          </span>
        </>
      )}
    </div>
  );
}
