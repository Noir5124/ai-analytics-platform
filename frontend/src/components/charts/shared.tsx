import { useEffect, useState } from "react";
import { themeVar } from "../../lib/charts";
import { formatAxis, formatValue } from "../../lib/format";
import { chartColor } from "../../lib/results";

/** Re-renders a chart when the theme class on <html> changes, so colours read from CSS variables are resolved again. */
export function useChartTheme(): number {
  const [version, setVersion] = useState(0);
  useEffect(() => {
    // The provider flips the class in an effect, after children render; watching the attribute re-renders once the variables really changed.
    const root = document.documentElement;
    const obs = new MutationObserver(() => setVersion((v) => v + 1));
    obs.observe(root, { attributes: true, attributeFilter: ["class", "data-theme"] });
    return () => obs.disconnect();
  }, []);
  return version;
}

export const tick = () => ({ fontSize: 11, fill: themeVar("chart-muted") });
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
    <div className="rounded-lg border border-line bg-surface px-3 py-2 text-xs shadow-pop">
      {heading !== undefined && heading !== "" && <p className="mb-1 font-medium text-ink">{heading}</p>}
      {payload.map((p, i) => (
        <p key={`${p.dataKey ?? i}`} className="flex items-center gap-2 text-ink-2">
          <span aria-hidden="true" className="h-2 w-2 rounded-full" style={{ backgroundColor: p.color }} />
          {showNames && p.name !== undefined && <span>{p.name}</span>}
          <span className="ml-auto pl-3 font-medium tabular-nums text-ink">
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
    <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-2">
      {items.map((i) => (
        <li key={i.label} className="flex items-center gap-1.5">
          <span aria-hidden="true" className="h-2 w-2 rounded-full" style={{ backgroundColor: i.color }} />
          {i.label}
        </li>
      ))}
    </ul>
  );
}
