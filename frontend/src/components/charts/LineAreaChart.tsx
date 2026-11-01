import { Area, AreaChart, CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { seriesColor } from "../../lib/charts";
import type { ChartSpec } from "../../lib/charts";
import { ChartTooltip, Legend, axisFormatter, gridStroke, tick, useChartTheme } from "./shared";

export function LineAreaChart({ spec }: { spec: ChartSpec }) {
  useChartTheme();
  const unit = spec.unit;
  const xKey = spec.x ?? "x";
  const multi = spec.series.length > 1;
  const partial = (spec.annotations ?? []).filter((a) => a.type === "partial_first_period" || a.type === "partial_last_period");
  const common = (
    <>
      <CartesianGrid vertical={false} stroke={gridStroke()} />
      <XAxis dataKey={xKey} tick={tick()} tickLine={false} axisLine={false} minTickGap={24} />
      <YAxis tick={tick()} tickLine={false} axisLine={false} width={56} tickFormatter={axisFormatter(unit)} />
      <Tooltip content={<ChartTooltip unit={unit} showNames={multi} />} />
      {partial.map((a) => (
        <ReferenceLine
          key={`${a.type}-${String(a.label)}`}
          x={String(a.label)}
          stroke={tick().fill}
          strokeDasharray="4 3"
          label={{ value: "partial", position: "insideTopRight", fontSize: 10, fill: tick().fill }}
        />
      ))}
    </>
  );
  return (
    <div>
      <div className="h-64">
        <ResponsiveContainer width="100%" height="100%">
          {spec.type === "area" ? (
            <AreaChart data={spec.data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
              {common}
              {spec.series.map((s, i) => (
                <Area
                  key={s.key}
                  type="monotone"
                  dataKey={s.key}
                  name={s.label}
                  stroke={seriesColor(i)}
                  fill={seriesColor(i)}
                  fillOpacity={0.12}
                  strokeWidth={2}
                  dot={false}
                  isAnimationActive={false}
                />
              ))}
            </AreaChart>
          ) : (
            <LineChart data={spec.data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
              {common}
              {spec.series.map((s, i) => (
                <Line key={s.key} type="monotone" dataKey={s.key} name={s.label} stroke={seriesColor(i)} strokeWidth={2} dot={false} isAnimationActive={false} />
              ))}
            </LineChart>
          )}
        </ResponsiveContainer>
      </div>
      {multi && <Legend items={spec.series.map((s, i) => ({ label: s.label, color: seriesColor(i) }))} />}
    </div>
  );
}
