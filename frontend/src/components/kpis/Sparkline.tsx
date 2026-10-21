const W = 120;
const H = 36;
const PAD = 3;

/** Tiny trend line for KPI cards (hand-drawn SVG: no chart library needed at this size). */
export function Sparkline({ values, label }: { values: number[]; label: string }) {
  if (values.length < 2) return null;
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const span = hi - lo || 1;
  const pts = values.map((v, i) => [PAD + (i / (values.length - 1)) * (W - 2 * PAD), H - PAD - ((v - lo) / span) * (H - 2 * PAD)] as const);
  const line = pts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  return (
    <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label={label} className="h-9 w-full overflow-visible">
      <polygon points={`${PAD},${H} ${line} ${W - PAD},${H}`} className="fill-primary/10" />
      <polyline points={line} fill="none" className="stroke-primary" strokeWidth={1.75} strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}
