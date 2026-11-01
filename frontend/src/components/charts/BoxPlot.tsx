import { useChartTheme } from "./shared";
import { themeVar } from "../../lib/charts";
import type { ChartSpec } from "../../lib/charts";
import { formatAxis, formatValue } from "../../lib/format";
import { chartColor } from "../../lib/results";

const W = 600;
const H = 80;
const PAD = 28;

export function BoxPlot({ spec }: { spec: ChartSpec }) {
  useChartTheme();
  const d = spec.data[0] as Record<string, number> | undefined;
  if (!d) return null;
  const { min, q1, median, q3, max } = d;
  const span = max - min || 1;
  const sx = (v: number) => PAD + ((v - min) / span) * (W - 2 * PAD);
  const mid = 28;
  const ticks = Array.from({ length: 5 }, (_, i) => min + (span * i) / 4);
  const primary = chartColor("primary");
  const text = themeVar("chart-text");
  const stats: [string, number][] = [["Lower whisker", min], ["Q1", q1], ["Median", median], ["Q3", q3], ["Upper whisker", max]];
  return (
    <div>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={`Box plot, median ${formatValue(median, spec.unit)}`} fontFamily="inherit">
        <line x1={sx(min)} x2={sx(max)} y1={mid} y2={mid} stroke={text} strokeWidth={1.5} />
        <line x1={sx(min)} x2={sx(min)} y1={mid - 8} y2={mid + 8} stroke={text} strokeWidth={1.5} />
        <line x1={sx(max)} x2={sx(max)} y1={mid - 8} y2={mid + 8} stroke={text} strokeWidth={1.5} />
        <rect x={sx(q1)} y={mid - 16} width={Math.max(2, sx(q3) - sx(q1))} height={32} rx={4} fill={primary} fillOpacity={0.25} stroke={primary} strokeWidth={1.5} />
        <line x1={sx(median)} x2={sx(median)} y1={mid - 16} y2={mid + 16} stroke={primary} strokeWidth={3} />
        {ticks.map((t, i) => (
          <text key={i} x={sx(t)} y={H - 8} textAnchor="middle" fontSize={11} fill={text}>
            {formatAxis(t, spec.unit)}
          </text>
        ))}
      </svg>
      <dl className="mt-2 grid grid-cols-5 gap-2 text-center text-xs">
        {stats.map(([label, v]) => (
          <div key={label}>
            <dt className="text-ink-2">{label}</dt>
            <dd className="font-medium tabular-nums text-ink">{formatValue(v, spec.unit)}</dd>
          </div>
        ))}
      </dl>
      {Number(d.outliers) > 0 && (
        <p className="mt-2 text-center text-xs text-ink-2">{Number(d.outliers).toLocaleString()} values fall outside the whiskers</p>
      )}
    </div>
  );
}
