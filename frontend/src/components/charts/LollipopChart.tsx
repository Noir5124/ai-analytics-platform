import { useChartTheme } from "./shared";
import type { ChartSpec } from "../../lib/charts";
import { formatValue } from "../../lib/format";

const OTHER = "Other";
const ACCENT: Record<string, string> = {
  money: "bg-cat-money", operations: "bg-cat-operations", quality: "bg-cat-quality", people: "bg-cat-people", marketing: "bg-cat-marketing", other: "bg-cat-other",
};
const ACCENT_TEXT: Record<string, string> = {
  money: "text-cat-money", operations: "text-cat-operations", quality: "text-cat-quality", people: "text-cat-people", marketing: "text-cat-marketing", other: "text-cat-other",
};

/** Dot-and-stem chart for averages and rates, with an optional dashed reference line. Drawn in HTML so it stays crisp and
 *  responsive; the top value is full colour, the rest lighter. */
export function LollipopChart({ spec }: { spec: ChartSpec }) {
  useChartTheme();
  const key = spec.series[0]?.key ?? "value";
  const rows = spec.data
    .map((r) => ({ label: String(r.label ?? ""), value: Number(r[key]) }))
    .filter((r) => Number.isFinite(r.value));
  if (rows.length === 0) return null;
  const ref = spec.reference?.value;
  const values = rows.map((r) => r.value);
  const lo = Math.min(0, ...values, ...(ref !== undefined ? [ref] : []));
  const hi = Math.max(...values, ...(ref !== undefined ? [ref] : []));
  const span = hi - lo || 1;
  const pos = (v: number) => ((v - lo) / span) * 100;
  const topValue = Math.max(...rows.filter((r) => r.label !== OTHER).map((r) => r.value), -Infinity);
  const bg = ACCENT[spec.accent ?? ""] ?? "bg-primary";
  const text = ACCENT_TEXT[spec.accent ?? ""] ?? "text-primary";
  return (
    <div>
      <ul role="list" aria-label={spec.title}>
        {rows.map((r, i) => {
          const isTop = spec.highlightTop !== false && r.value === topValue && r.label !== OTHER;
          const dim = spec.highlightTop !== false && !isTop ? "opacity-60" : "";
          return (
            <li
              key={`${i}-${r.label}`}
              data-testid="lollipop-row"
              data-top={isTop || undefined}
              title={`${r.label}: ${formatValue(r.value, spec.unit)}`}
              className="grid h-8 grid-cols-[minmax(4rem,9rem)_1fr_4.5rem] items-center gap-3 text-xs"
            >
              <span className="truncate text-ink">{r.label}</span>
              <span className="relative block h-full">
                <span aria-hidden="true" className="absolute inset-x-0 top-1/2 h-px bg-surface-3" />
                {ref !== undefined && <span aria-hidden="true" className="absolute inset-y-0 w-px border-l border-dashed border-line-strong" style={{ left: `${pos(ref)}%` }} />}
                <span aria-hidden="true" className={`absolute top-1/2 h-0.5 -translate-y-1/2 rounded-full ${bg} ${dim}`} style={{ left: `${pos(Math.min(0, r.value))}%`, width: `${Math.abs(pos(r.value) - pos(0))}%` }} />
                <span
                  aria-hidden="true"
                  className={`absolute top-1/2 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-surface shadow-sm ${bg} ${dim} ${isTop ? "h-4 w-4" : "h-3 w-3"}`}
                  style={{ left: `${pos(r.value)}%` }}
                />
              </span>
              <span className={`text-right font-medium tabular-nums ${isTop ? text : "text-ink"}`}>{formatValue(r.value, spec.unit)}</span>
            </li>
          );
        })}
      </ul>
      {spec.reference && (
        <p className="mt-2 flex items-center gap-2 text-xs text-ink-2">
          <span aria-hidden="true" className="inline-block h-3 border-l border-dashed border-line-strong" />
          {spec.reference.label} {formatValue(spec.reference.value, spec.unit)}
        </p>
      )}
    </div>
  );
}
