const W = 120;
const H = 36;
const PAD = 3;

const toPoints = (pts: (readonly [number, number])[]) => pts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");

/** Tiny trend line for KPI cards (hand-drawn SVG: no chart library needed at this size). With `partialLast`
 *  the final point is an incomplete period, so its segment is drawn dashed and muted. */
export function Sparkline({ values, label, partialLast = false }: { values: number[]; label: string; partialLast?: boolean }) {
  if (values.length < 2) return null;
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const span = hi - lo || 1;
  const pts = values.map((v, i) => [PAD + (i / (values.length - 1)) * (W - 2 * PAD), H - PAD - ((v - lo) / span) * (H - 2 * PAD)] as const);
  const solid = partialLast && pts.length > 2 ? pts.slice(0, -1) : partialLast ? [] : pts;
  const tail = partialLast ? pts.slice(-2) : [];
  const stroke = { fill: "none", strokeWidth: 1.75, strokeLinejoin: "round", strokeLinecap: "round", vectorEffect: "non-scaling-stroke" } as const;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label={label} className="h-9 w-full overflow-visible">
      <polygon points={`${PAD},${H} ${toPoints(pts)} ${W - PAD},${H}`} className="fill-primary/10" />
      {solid.length >= 2 && <polyline data-testid="spark-solid" points={toPoints(solid)} className="stroke-primary" {...stroke} />}
      {tail.length === 2 && (
        <polyline data-testid="spark-partial" points={toPoints(tail)} className="stroke-muted" strokeDasharray="3 3" {...stroke} />
      )}
    </svg>
  );
}
