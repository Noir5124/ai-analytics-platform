import { Bar, BarChart as RBarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { seriesColor } from "../../lib/charts";
import type { ChartSpec } from "../../lib/charts";
import { formatAxis } from "../../lib/format";
import { chartColor } from "../../lib/results";
import { ChartTooltip, gridStroke, tick, useChartTheme } from "./shared";

export function HistogramChart({ spec }: { spec: ChartSpec }) {
  useChartTheme();
  const unit = spec.unit;
  const key = spec.series[0]?.key ?? "count";
  const rows = spec.data.map((r, i) => ({
    bin: i,
    x0: Number(r.x0),
    count: Number(r[key] ?? 0),
    range: `${formatAxis(Number(r.x0), unit)} to ${formatAxis(Number(r.x1), unit)}`,
  }));
  return (
    <div className="h-56">
      <ResponsiveContainer width="100%" height="100%">
        <RBarChart data={rows} barCategoryGap={1} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} stroke={gridStroke()} />
          <XAxis dataKey="bin" tickFormatter={(i: number) => formatAxis(Number(rows[i]?.x0), unit)} tick={tick()} tickLine={false} axisLine={false} interval="preserveStartEnd" minTickGap={20} />
          <YAxis tick={tick()} tickLine={false} axisLine={false} width={44} allowDecimals={false} />
          <Tooltip
            cursor={{ fill: chartColor("frost"), fillOpacity: 0.4 }}
            content={<ChartTooltip unit="count" title={(l) => rows[Number(l)]?.range ?? ""} showNames={false} />}
          />
          <Bar dataKey="count" name={spec.series[0]?.label ?? "Rows"} fill={seriesColor(0)} radius={[2, 2, 0, 0]} isAnimationActive={false} />
        </RBarChart>
      </ResponsiveContainer>
    </div>
  );
}
