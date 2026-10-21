import { Bar, BarChart as RBarChart, Cell, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { seriesColor, truncate } from "../../lib/charts";
import type { ChartSpec } from "../../lib/charts";
import { chartColor } from "../../lib/results";
import { ChartTooltip, axisFormatter, tick } from "./shared";

const OTHER = "Other";

export function BarChart({ spec }: { spec: ChartSpec }) {
  const unit = spec.unit;
  const horizontal = spec.type === "hbar";
  const key = spec.series[0]?.key ?? "value";
  const rows = spec.data;
  const longest = Math.max(0, ...rows.map((r) => String(r.label ?? "").length));
  const labelWidth = Math.min(170, Math.max(64, longest * 6.4));
  const fillFor = (label: unknown) => (label === OTHER ? chartColor("muted") : seriesColor(0));
  const fmt = axisFormatter(unit);
  return (
    <div style={{ height: horizontal ? Math.max(160, rows.length * 30 + 16) : 260 }}>
      <ResponsiveContainer width="100%" height="100%">
        <RBarChart data={rows} layout={horizontal ? "vertical" : "horizontal"} margin={{ top: 8, right: horizontal ? 52 : 8, bottom: 0, left: 0 }}>
          {horizontal ? (
            <>
              <XAxis type="number" hide />
              <YAxis type="category" dataKey="label" width={labelWidth} tick={tick()} tickLine={false} axisLine={false} tickFormatter={(v: string) => truncate(String(v), 26)} />
            </>
          ) : (
            <>
              <XAxis dataKey="label" tick={tick()} tickLine={false} axisLine={false} tickFormatter={(v: string) => truncate(String(v), 12)} />
              <YAxis tick={tick()} tickLine={false} axisLine={false} width={56} tickFormatter={fmt} />
            </>
          )}
          <Tooltip cursor={{ fill: chartColor("frost"), fillOpacity: 0.4 }} content={<ChartTooltip unit={unit} showNames={false} />} />
          <Bar dataKey={key} name={spec.series[0]?.label ?? "Value"} radius={horizontal ? [0, 4, 4, 0] : [4, 4, 0, 0]} barSize={horizontal ? 16 : undefined} isAnimationActive={false}>
            {rows.map((r, i) => (
              <Cell key={i} fill={fillFor(r.label)} />
            ))}
            {horizontal && <LabelList dataKey={key} position="right" formatter={fmt} style={tick()} />}
          </Bar>
        </RBarChart>
      </ResponsiveContainer>
    </div>
  );
}
