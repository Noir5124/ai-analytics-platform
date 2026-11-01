import { Bar, BarChart as RBarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { seriesColor, truncate } from "../../lib/charts";
import type { ChartSpec } from "../../lib/charts";
import { chartColor } from "../../lib/results";
import { ChartTooltip, Legend, gridStroke, tick, useChartTheme } from "./shared";

export function StackedBarChart({ spec }: { spec: ChartSpec }) {
  useChartTheme();
  const rows = spec.data;
  const longest = Math.max(0, ...rows.map((r) => String(r.label ?? "").length));
  const labelWidth = Math.min(150, Math.max(64, longest * 6.4));
  return (
    <div>
      <div style={{ height: Math.max(180, rows.length * 30 + 24) }}>
        <ResponsiveContainer width="100%" height="100%">
          <RBarChart data={rows} layout="vertical" margin={{ top: 4, right: 16, bottom: 0, left: 0 }}>
            <CartesianGrid horizontal={false} stroke={gridStroke()} />
            <XAxis type="number" tick={tick()} tickLine={false} axisLine={false} allowDecimals={false} />
            <YAxis type="category" dataKey="label" width={labelWidth} tick={tick()} tickLine={false} axisLine={false} tickFormatter={(v: string) => truncate(String(v), 24)} />
            <Tooltip cursor={{ fill: chartColor("frost"), fillOpacity: 0.4 }} content={<ChartTooltip unit={spec.unit} />} />
            {spec.series.map((s, i) => (
              <Bar key={s.key} dataKey={s.key} name={s.label} stackId="a" fill={seriesColor(i)} barSize={16} isAnimationActive={false} />
            ))}
          </RBarChart>
        </ResponsiveContainer>
      </div>
      <Legend items={spec.series.map((s, i) => ({ label: s.label, color: seriesColor(i) }))} />
    </div>
  );
}
