import { Bar, BarChart as RBarChart, Cell, LabelList, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { accentColor, seriesColor, truncate } from "../../lib/charts";
import type { ChartSpec } from "../../lib/charts";
import { chartColor } from "../../lib/results";
import { ChartTooltip, axisFormatter, tick, useChartTheme } from "./shared";

const OTHER = "Other";

export function BarChart({ spec }: { spec: ChartSpec }) {
  useChartTheme();
  const unit = spec.unit;
  const horizontal = spec.type === "hbar";
  const key = spec.series[0]?.key ?? "value";
  const rows = spec.data;
  const longest = Math.max(0, ...rows.map((r) => String(r.label ?? "").length));
  const labelWidth = Math.min(170, Math.max(64, longest * 6.4));
  const base = spec.accent ? accentColor(spec.accent) : seriesColor(0);
  const fmt = axisFormatter(unit);
  const ref = spec.reference;
  const nums = rows.filter((r) => r.label !== OTHER).map((r) => Number(r[key]));
  const max = Math.max(...nums);
  const min = Math.min(...nums);
  // darker = larger when `gradient`; otherwise the largest bar is full colour and the rest lighter
  const opacityFor = (label: unknown, value: number) => {
    if (label === OTHER) return 1;
    if (spec.gradient) return max === min ? 1 : 0.35 + 0.65 * ((value - min) / (max - min));
    if (spec.highlightTop !== false && nums.length >= 2 && value !== max) return 0.55;
    return 1;
  };
  const refLabel = ref ? `${ref.label} ${fmt(ref.value)}` : "";
  return (
    <div style={{ height: horizontal ? Math.max(160, rows.length * 30 + 16) : 260 }}>
      <ResponsiveContainer width="100%" height="100%">
        <RBarChart data={rows} layout={horizontal ? "vertical" : "horizontal"} margin={{ top: ref ? 20 : 8, right: horizontal ? 52 : 8, bottom: 0, left: 0 }}>
          {horizontal ? (
            <>
              <XAxis type="number" hide domain={[(dm: number) => Math.min(0, dm), (dm: number) => Math.max(dm, ref?.value ?? dm)]} />
              <YAxis type="category" dataKey="label" width={labelWidth} tick={tick()} tickLine={false} axisLine={false} tickFormatter={(v: string) => truncate(String(v), 26)} />
            </>
          ) : (
            <>
              <XAxis dataKey="label" tick={tick()} tickLine={false} axisLine={false} tickFormatter={(v: string) => truncate(String(v), 12)} />
              <YAxis tick={tick()} tickLine={false} axisLine={false} width={56} tickFormatter={fmt} />
            </>
          )}
          {ref && (
            <ReferenceLine
              {...(horizontal ? { x: ref.value } : { y: ref.value })}
              stroke={tick().fill}
              strokeDasharray="4 3"
              label={{ value: refLabel, position: horizontal ? "top" : "insideTopRight", fontSize: 10, fill: tick().fill }}
            />
          )}
          <Tooltip cursor={{ fill: chartColor("frost"), fillOpacity: 0.4 }} content={<ChartTooltip unit={unit} showNames={false} />} />
          <Bar dataKey={key} name={spec.series[0]?.label ?? "Value"} radius={horizontal ? [0, 4, 4, 0] : [4, 4, 0, 0]} barSize={horizontal ? 16 : undefined} isAnimationActive={false}>
            {rows.map((r, i) => (
              <Cell key={i} fill={r.label === OTHER ? chartColor("muted") : base} fillOpacity={opacityFor(r.label, Number(r[key]))} />
            ))}
            {horizontal && <LabelList dataKey={key} position="right" formatter={fmt} style={tick()} />}
          </Bar>
        </RBarChart>
      </ResponsiveContainer>
    </div>
  );
}
