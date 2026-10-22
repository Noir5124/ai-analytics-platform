import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { chartColor } from "../../lib/results";
import { formatWhole } from "../../lib/format";
import { periodLabelLong, periodName } from "../../lib/kpis";
import type { ChartSpec } from "../../lib/charts";
import { axisFormatter, gridStroke, tick } from "../charts/shared";

type Row = Record<string, unknown>;

interface Band {
  level: number;
  lower: string;
  upper: string;
}

/** The bands and start marker the backend describes in the chart's annotations (row keys, not values). */
export function forecastParts(spec: ChartSpec) {
  const bands = (spec.annotations ?? []).filter((a) => a.type === "forecast_band") as unknown as Band[];
  const start = (spec.annotations ?? []).find((a) => a.type === "forecast_start");
  return { bands: [...bands].sort((a, b) => b.level - a.level), start: start ? String(start.label) : null };
}

const num = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
const opacity = (level: number) => (level >= 95 ? 0.12 : 0.26);

interface TipProps {
  active?: boolean;
  label?: string;
  payload?: { payload?: Row }[];
  unit?: string;
  bands: Band[];
  start: string | null;
  labels: string[];
}

function ForecastTooltip({ active, payload, label, unit, bands, start, labels }: TipProps) {
  const row = payload?.[0]?.payload;
  if (!active || !row || label === undefined) return null;
  const isForecast = start !== null && labels.indexOf(label) >= labels.indexOf(start);
  const value = isForecast ? row.forecast : row.history;
  return (
    <div className="rounded-lg border border-frost bg-white px-3 py-2 text-xs shadow-md">
      <p className="mb-1 font-medium text-primary-900">{periodLabelLong(label)}</p>
      {num(value) && (
        <p className="flex justify-between gap-4 text-muted-700">
          {isForecast ? "Forecast" : "Actual"}
          <span className="font-medium tabular-nums text-primary-900">{formatWhole(value, unit)}</span>
        </p>
      )}
      {isForecast &&
        [...bands].reverse().map((b) =>
          num(row[b.lower]) && num(row[b.upper]) ? (
            <p key={b.level} className="flex justify-between gap-4 text-muted-700">
              {b.level}% range
              <span className="tabular-nums text-primary-900">
                {formatWhole(row[b.lower] as number, unit)} to {formatWhole(row[b.upper] as number, unit)}
              </span>
            </p>
          ) : null,
        )}
    </div>
  );
}

/** History as a solid line, the forecast dashed, and the 80% and 95% ranges as shaded bands that widen with time. */
export function ForecastChart({ spec }: { spec: ChartSpec }) {
  const xKey = spec.x ?? "x";
  const { bands, start } = forecastParts(spec);
  const primary = chartColor("primary");
  // Recharts draws a band from a [low, high] pair under one key
  const data = spec.data.map((r) => {
    const out: Row = { ...r };
    bands.forEach((b) => {
      if (num(r[b.lower]) && num(r[b.upper])) out[`band${b.level}`] = [r[b.lower], r[b.upper]];
    });
    return out;
  });
  const labels = spec.data.map((r) => String(r[xKey]));
  return (
    <div>
      <div className="h-72" data-testid="forecast-chart">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={data} margin={{ top: 16, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke={gridStroke()} />
            <XAxis dataKey={xKey} tick={tick()} tickLine={false} axisLine={false} minTickGap={24} tickFormatter={(v: string) => periodName(v)} />
            <YAxis tick={tick()} tickLine={false} axisLine={false} width={56} tickFormatter={axisFormatter(spec.unit)} domain={["auto", "auto"]} />
            <Tooltip content={<ForecastTooltip unit={spec.unit} bands={bands} start={start} labels={labels} />} />
            {bands.map((b) => (
              <Area
                key={b.level}
                dataKey={`band${b.level}`}
                name={`${b.level}% range`}
                type="monotone"
                stroke="none"
                fill={primary}
                fillOpacity={opacity(b.level)}
                isAnimationActive={false}
                activeDot={false}
                legendType="none"
              />
            ))}
            {start && (
              <ReferenceLine
                x={start}
                stroke={tick().fill}
                strokeDasharray="4 3"
                label={{ value: "forecast starts", position: "insideTopLeft", fontSize: 10, fill: tick().fill }}
              />
            )}
            <Line dataKey="history" name="History" type="monotone" stroke={primary} strokeWidth={2} dot={false} isAnimationActive={false} />
            <Line
              dataKey="forecast"
              name="Forecast"
              type="monotone"
              stroke={primary}
              strokeWidth={2}
              strokeDasharray="6 4"
              dot={{ r: 3, fill: primary, strokeWidth: 0 }}
              isAnimationActive={false}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <ul className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted-700" aria-label="Chart key">
        <li className="flex items-center gap-1.5">
          <span aria-hidden="true" className="h-0.5 w-5 bg-primary" />
          Actual
        </li>
        <li className="flex items-center gap-1.5">
          <span aria-hidden="true" className="w-5 border-t-2 border-dashed border-primary" />
          Forecast
        </li>
        {[...bands].reverse().map((b) => (
          <li key={b.level} className="flex items-center gap-1.5">
            <span aria-hidden="true" className="h-2.5 w-4 rounded-sm bg-primary" style={{ opacity: opacity(b.level) + 0.1 }} />
            {b.level}% range
          </li>
        ))}
      </ul>
    </div>
  );
}
