import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { ChartSpec } from "../../lib/charts";
import { formatAxis } from "../../lib/format";
import { chartColor } from "../../lib/results";
import { ChartTooltip, gridStroke, tick, useChartTheme } from "../charts/shared";

/** Score on the rows the model learned from (dashed, muted) against unseen rows (solid) as the training set grows. */
export function LearningCurveChart({ spec }: { spec: ChartSpec }) {
  useChartTheme();
  const primary = chartColor("primary");
  const muted = chartColor("muted");
  return (
    <div>
      <div className="h-56" data-testid="learning-curve-chart">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={spec.data} margin={{ top: 8, right: 12, bottom: 18, left: 0 }}>
            <CartesianGrid vertical={false} stroke={gridStroke()} />
            <XAxis
              dataKey="rows"
              tick={tick()}
              tickLine={false}
              axisLine={false}
              tickFormatter={(v: number) => formatAxis(v)}
              label={{ value: "Rows used for learning", position: "insideBottom", offset: -10, fontSize: 11, fill: tick().fill }}
            />
            <YAxis tick={tick()} tickLine={false} axisLine={false} width={44} domain={["auto", "auto"]} tickFormatter={(v: number) => (spec.y ? formatAxis(v) : v.toFixed(2))} />
            <Tooltip content={<ChartTooltip title={(l) => `${Number(l).toLocaleString()} rows`} />} />
            <Line dataKey="cv" name="Unseen rows" type="monotone" stroke={primary} strokeWidth={2} dot={{ r: 3, fill: primary, strokeWidth: 0 }} isAnimationActive={false} />
            <Line dataKey="train" name="Training rows" type="monotone" stroke={muted} strokeWidth={2} strokeDasharray="6 4" dot={{ r: 3, fill: muted, strokeWidth: 0 }} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
      {spec.y && <p className="mt-1 text-xs text-ink-2">{spec.y}</p>}
      <ul className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-xs text-ink-2" aria-label="Chart key">
        <li className="flex items-center gap-1.5">
          <span aria-hidden="true" className="h-0.5 w-5 bg-primary" />
          Unseen rows
        </li>
        <li className="flex items-center gap-1.5">
          <span aria-hidden="true" className="w-5 border-t-2 border-dashed border-line-strong" />
          Training rows
        </li>
      </ul>
    </div>
  );
}
