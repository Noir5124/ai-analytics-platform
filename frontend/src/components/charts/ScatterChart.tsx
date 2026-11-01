import { CartesianGrid, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart as RScatterChart, Tooltip, XAxis, YAxis } from "recharts";
import { seriesColor } from "../../lib/charts";
import type { ChartSpec } from "../../lib/charts";
import { formatAxis, formatValue } from "../../lib/format";
import { ChartTooltip, gridStroke, tick, useChartTheme } from "./shared";

interface LinearFit {
  slope: number;
  intercept: number;
  r: number;
  n: number;
}

export function ScatterChart({ spec }: { spec: ChartSpec }) {
  useChartTheme();
  const xs = spec.data.map((p) => Number(p.x));
  const fit = (spec.annotations ?? []).find((a) => a.type === "linear_fit") as unknown as LinearFit | undefined;
  const x0 = Math.min(...xs);
  const x1 = Math.max(...xs);
  // y = x: where a perfect prediction would sit (set by the predicted-vs-actual chart)
  const identity = (spec.annotations ?? []).some((a) => a.type === "identity_line");
  const lo = Math.min(x0, ...spec.data.map((p) => Number(p.y)));
  const hi = Math.max(x1, ...spec.data.map((p) => Number(p.y)));
  return (
    <div>
      <div className="h-64">
        <ResponsiveContainer width="100%" height="100%">
          <RScatterChart margin={{ top: 8, right: 12, bottom: 18, left: 0 }}>
            <CartesianGrid stroke={gridStroke()} />
            <XAxis
              type="number"
              dataKey="x"
              name={spec.x}
              tick={tick()}
              tickLine={false}
              axisLine={false}
              tickFormatter={(v: number) => formatAxis(v)}
              label={{ value: spec.x, position: "insideBottom", offset: -10, fontSize: 11, fill: tick().fill }}
              domain={["auto", "auto"]}
            />
            <YAxis type="number" dataKey="y" name={spec.y} tick={tick()} tickLine={false} axisLine={false} width={56} tickFormatter={(v: number) => formatAxis(v)} domain={["auto", "auto"]} />
            <Tooltip cursor={{ strokeDasharray: "3 3" }} content={<ChartTooltip unit={spec.unit} />} />
            <Scatter data={spec.data} fill={seriesColor(0)} fillOpacity={0.5} isAnimationActive={false} />
            {identity && (
              <ReferenceLine segment={[{ x: lo, y: lo }, { x: hi, y: hi }]} stroke={tick().fill} strokeDasharray="5 4" strokeWidth={1.5} ifOverflow="hidden" />
            )}
            {fit && (
              <ReferenceLine
                segment={[
                  { x: x0, y: fit.slope * x0 + fit.intercept },
                  { x: x1, y: fit.slope * x1 + fit.intercept },
                ]}
                stroke={seriesColor(3)}
                strokeWidth={2}
                ifOverflow="hidden"
              />
            )}
          </RScatterChart>
        </ResponsiveContainer>
      </div>
      {identity && <p className="mt-1 text-xs text-ink-2">Dashed line: a perfect prediction. Dots closer to it are better.</p>}
      {fit && (
        <p className="mt-1 text-xs text-ink-2">
          Trend line: r = {formatValue(fit.r, "ratio")} across {formatValue(fit.n, "count")} rows
          {spec.data.length < fit.n && ` (${formatValue(spec.data.length, "count")} sampled points shown)`}
        </p>
      )}
    </div>
  );
}
