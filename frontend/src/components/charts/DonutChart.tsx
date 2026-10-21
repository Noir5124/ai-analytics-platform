import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { seriesColor } from "../../lib/charts";
import type { ChartSpec } from "../../lib/charts";
import { formatValue } from "../../lib/format";
import { ChartTooltip } from "./shared";

export function DonutChart({ spec }: { spec: ChartSpec }) {
  const key = spec.series[0]?.key ?? "value";
  const rows = spec.data.map((r) => ({ label: String(r.label ?? ""), value: Number(r[key] ?? 0) }));
  const total = rows.reduce((sum, r) => sum + r.value, 0);
  return (
    <div className="flex flex-col items-center gap-4 sm:flex-row">
      <div className="h-44 w-44 shrink-0">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie data={rows} dataKey="value" nameKey="label" innerRadius="62%" outerRadius="100%" paddingAngle={2} stroke="none" isAnimationActive={false}>
              {rows.map((r, i) => (
                <Cell key={`${i}-${r.label}`} fill={seriesColor(i)} />
              ))}
            </Pie>
            <Tooltip content={<ChartTooltip unit={spec.unit} showNames />} />
          </PieChart>
        </ResponsiveContainer>
      </div>
      <ul className="w-full min-w-0 flex-1 space-y-1.5 text-xs">
        {rows.map((r, i) => (
          <li key={`${i}-${r.label}`} className="flex items-center gap-2">
            <span aria-hidden="true" className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ backgroundColor: seriesColor(i) }} />
            <span className="min-w-0 flex-1 truncate text-primary-900" title={r.label}>{r.label}</span>
            <span className="tabular-nums text-muted-700">{formatValue(r.value, spec.unit)}</span>
            <span className="w-12 text-right font-medium tabular-nums text-primary-900">{total > 0 ? `${((r.value / total) * 100).toFixed(1)}%` : "—"}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
