import { themeVar } from "../../lib/charts";
import { formatAxis, formatValue } from "../../lib/format";
import { chartColor } from "../../lib/results";

export const tick = () => ({ fontSize: 11, fill: themeVar("chart-text") });
export const gridStroke = () => chartColor("frost");

interface TooltipEntry {
  name?: string | number;
  value?: number | string;
  color?: string;
  dataKey?: string | number;
}

interface TooltipProps {
  active?: boolean;
  payload?: TooltipEntry[];
  label?: string | number;
  unit?: string;
  title?: (label: string | number | undefined) => string;
  showNames?: boolean;
}

/** Shared hover card for all Recharts-based charts. */
export function ChartTooltip({ active, payload, label, unit, title, showNames = true }: TooltipProps) {
  if (!active || !payload || payload.length === 0) return null;
  const heading = title ? title(label) : label;
  return (
    <div className="rounded-lg border border-frost bg-white px-3 py-2 text-xs shadow-md">
      {heading !== undefined && heading !== "" && <p className="mb-1 font-medium text-primary-900">{heading}</p>}
      {payload.map((p, i) => (
        <p key={`${p.dataKey ?? i}`} className="flex items-center gap-2 text-muted-700">
          <span aria-hidden="true" className="h-2 w-2 rounded-full" style={{ backgroundColor: p.color }} />
          {showNames && p.name !== undefined && <span>{p.name}</span>}
          <span className="ml-auto pl-3 font-medium tabular-nums text-primary-900">
            {typeof p.value === "number" ? formatValue(p.value, unit) : p.value}
          </span>
        </p>
      ))}
    </div>
  );
}

export const axisFormatter = (unit?: string) => (v: number) => formatAxis(v, unit);

export function Legend({ items }: { items: { label: string; color: string }[] }) {
  return (
    <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-700">
      {items.map((i) => (
        <li key={i.label} className="flex items-center gap-1.5">
          <span aria-hidden="true" className="h-2 w-2 rounded-full" style={{ backgroundColor: i.color }} />
          {i.label}
        </li>
      ))}
    </ul>
  );
}
