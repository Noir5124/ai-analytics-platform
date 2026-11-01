import { useChartTheme } from "./shared";
import { themeVar, truncate } from "../../lib/charts";
import type { ChartSpec } from "../../lib/charts";
import { chartColor } from "../../lib/results";

const CELL = 40;
const LEFT = 120;
const TOP = 8;
const BOTTOM = 96;

export function Heatmap({ spec }: { spec: ChartSpec }) {
  useChartTheme();
  const cells = spec.data as unknown as { x: string; y: string; value: number }[];
  const xs = [...new Set(cells.map((c) => c.x))];
  const ys = [...new Set(cells.map((c) => c.y))];
  const width = LEFT + xs.length * CELL + 8;
  const height = TOP + ys.length * CELL + BOTTOM;
  const positive = chartColor("primary");
  const negative = chartColor("danger");
  const text = themeVar("chart-text");
  const ink = themeVar("chart-ink");
  const onFill = themeVar("chart-on-fill");
  const baseY = TOP + ys.length * CELL + 14;
  return (
    <div>
      <svg viewBox={`0 0 ${width} ${height}`} className="mx-auto h-auto w-full" style={{ maxWidth: width * 1.4 }} role="img" aria-label={spec.title} fontFamily="inherit">
        {ys.map((y, r) => (
          <text key={y} x={LEFT - 8} y={TOP + r * CELL + CELL / 2 + 4} textAnchor="end" fontSize={11} fill={text}>
            {truncate(y, 18)}
          </text>
        ))}
        {xs.map((x, c) => (
          <text key={x} x={LEFT + c * CELL + CELL / 2} y={baseY} textAnchor="end" fontSize={11} fill={text} transform={`rotate(-40 ${LEFT + c * CELL + CELL / 2} ${baseY})`}>
            {truncate(x, 18)}
          </text>
        ))}
        {cells.map((cell) => {
          const r = ys.indexOf(cell.y);
          const c = xs.indexOf(cell.x);
          const strength = Math.min(1, Math.abs(cell.value));
          return (
            <g key={`${cell.x}|${cell.y}`}>
              <title>{`${cell.y} vs ${cell.x}: ${cell.value.toFixed(2)}`}</title>
              <rect x={LEFT + c * CELL + 1} y={TOP + r * CELL + 1} width={CELL - 2} height={CELL - 2} rx={4} fill={cell.value >= 0 ? positive : negative} fillOpacity={0.08 + strength * 0.85} />
              <text x={LEFT + c * CELL + CELL / 2} y={TOP + r * CELL + CELL / 2 + 4} textAnchor="middle" fontSize={10} fill={strength > 0.65 ? onFill : ink}>
                {cell.value.toFixed(2)}
              </text>
            </g>
          );
        })}
      </svg>
      <p className="mt-1 text-center text-xs text-ink-2">Darker means a stronger relationship; red cells move in opposite directions.</p>
    </div>
  );
}
