import { useChartTheme } from "../charts/shared";
import { themeVar, truncate } from "../../lib/charts";
import { chartColor } from "../../lib/results";

const CELL = 52;
const LEFT = 120;
const TOP = 8;
const BOTTOM = 96;

interface Props {
  title: string;
  labels: (string | number)[];
  counts: number[][];
}

/** Counts of unseen rows per (actual, predicted) pair. Shading is each cell's share of its actual class, so the
 *  diagonal shows how often each class is recognised regardless of how common it is. */
export function ConfusionMatrix({ title, labels, counts }: Props) {
  useChartTheme();
  const names = labels.map(String);
  const width = LEFT + names.length * CELL + 8;
  const height = TOP + names.length * CELL + BOTTOM;
  const primary = chartColor("primary");
  const text = themeVar("chart-text");
  const ink = themeVar("chart-ink");
  const onFill = themeVar("chart-on-fill");
  const baseY = TOP + names.length * CELL + 14;
  return (
    <div>
      <svg viewBox={`0 0 ${width} ${height}`} className="mx-auto h-auto w-full" style={{ maxWidth: width * 1.4 }} role="img" aria-label={title} fontFamily="inherit">
        {names.map((name, r) => (
          <text key={`y-${name}`} x={LEFT - 8} y={TOP + r * CELL + CELL / 2 + 4} textAnchor="end" fontSize={11} fill={text}>
            {`Actual ${truncate(name, 12)}`}
          </text>
        ))}
        {names.map((name, c) => (
          <text key={`x-${name}`} x={LEFT + c * CELL + CELL / 2} y={baseY} textAnchor="end" fontSize={11} fill={text} transform={`rotate(-40 ${LEFT + c * CELL + CELL / 2} ${baseY})`}>
            {`Predicted ${truncate(name, 12)}`}
          </text>
        ))}
        {counts.map((row, r) => {
          const total = row.reduce((s, n) => s + n, 0);
          return row.map((n, c) => {
            const share = total > 0 ? n / total : 0;
            return (
              <g key={`${r}-${c}`}>
                <title>{`Actual ${names[r]}, predicted ${names[c]}: ${n.toLocaleString()} rows (${Math.round(share * 100)}% of actual ${names[r]})`}</title>
                <rect x={LEFT + c * CELL + 1} y={TOP + r * CELL + 1} width={CELL - 2} height={CELL - 2} rx={4} fill={primary} fillOpacity={0.06 + share * 0.86} />
                <text x={LEFT + c * CELL + CELL / 2} y={TOP + r * CELL + CELL / 2 + 4} textAnchor="middle" fontSize={11} fill={share > 0.6 ? onFill : ink}>
                  {n.toLocaleString()}
                </text>
              </g>
            );
          });
        })}
      </svg>
      <p className="mt-1 text-center text-xs text-ink-2">Rows on the diagonal were predicted correctly. Darker means a larger share of that actual class.</p>
    </div>
  );
}
