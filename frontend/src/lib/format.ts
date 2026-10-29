export type Unit = "currency" | "percent" | "count" | "hours" | "days" | "km" | "kg" | "score" | "ratio" | "none";

const formatters = new Map<string, Intl.NumberFormat>();
function nf(min: number, max: number, compact = false): Intl.NumberFormat {
  const key = `${min}-${max}-${compact}`;
  let f = formatters.get(key);
  if (!f) {
    f = new Intl.NumberFormat("en-US", {
      minimumFractionDigits: min,
      maximumFractionDigits: max,
      ...(compact ? { notation: "compact" as const } : {}),
    });
    formatters.set(key, f);
  }
  return f;
}

const SUFFIX: Partial<Record<string, string>> = { hours: " h", days: " days", km: " km", kg: " kg" };

/** Plain numbers: up to 2 decimals, but tiny non-zero values keep 2 significant digits instead of rounding to 0. */
function plain(value: number, maxDigits: number): string {
  if (value !== 0 && Math.abs(value) < 0.01) return Number(value.toPrecision(2)).toString();
  return nf(0, maxDigits).format(value);
}

/** Human formatting of a computed value in its unit. Unit "none"/unknown is a plain number with no suffix. */
export function formatValue(value: number | null | undefined, unit?: string | null): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  switch (unit) {
    case "currency":
      return nf(2, 2).format(value);
    case "percent":
      return `${nf(1, 1).format(value)}%`;
    case "count":
      return nf(0, 0).format(value);
    case "hours":
    case "days":
    case "km":
    case "kg":
      return `${nf(0, 1).format(value)}${SUFFIX[unit]}`;
    case "score":
      return nf(0, 1).format(value);
    case "ratio":
      return plain(value, 2);
    default:
      return plain(value, 2);
  }
}

/** Short form for chart axes and bar labels (1.2K, 3.4M). */
export function formatAxis(value: number, unit?: string | null): string {
  if (!Number.isFinite(value)) return "";
  const abs = Math.abs(value);
  const base = abs >= 1000 ? nf(0, 1, true).format(value) : plain(value, abs < 10 ? 2 : 1);
  return unit === "percent" ? `${base}%` : base;
}

const COMPACT_FROM = 1_000_000;

/** Whether `formatValueCompact` shortens this value (so the exact figure should be offered elsewhere). */
export const isCompacted = (value: number | null | undefined, unit?: string | null): boolean =>
  typeof value === "number" && Number.isFinite(value) && Math.abs(value) >= COMPACT_FROM && unit !== "percent";

/** Like `formatValue`, but values from a million up are shortened ("156.3M") so they fit a KPI card. */
export function formatValueCompact(value: number | null | undefined, unit?: string | null): string {
  if (!isCompacted(value, unit)) return formatValue(value, unit);
  return `${nf(0, 1, true).format(value as number)}${SUFFIX[unit ?? ""] ?? ""}`;
}

/** Like `formatValue`, but from 1,000 up there are no decimals ("18,433", not "18,432.57"): for large errors and
 *  forecast figures where the cents are noise. Smaller values keep `formatValue`'s formatting. */
export function formatWhole(value: number | null | undefined, unit?: string | null): string {
  if (value === null || value === undefined || !Number.isFinite(value) || Math.abs(value) < 1000 || unit === "percent") {
    return formatValue(value, unit);
  }
  return `${nf(0, 0).format(value)}${SUFFIX[unit ?? ""] ?? ""}`;
}

const sig = (v: number, digits: number): string => new Intl.NumberFormat("en-US", { maximumSignificantDigits: digits }).format(v);

/** A formatter for a set of numbers that are shown side by side: `base` when it keeps every different value
 *  looking different, else the fewest significant digits (3 or 4) that do. Equal values stay equal. */
export function distinctFormatter(values: number[], base: (v: number) => string): (v: number) => string {
  const unique = [...new Set(values.filter(Number.isFinite))];
  const distinct = (f: (v: number) => string) => new Set(unique.map(f)).size === unique.length;
  if (distinct(base)) return base;
  for (const digits of [3, 4]) {
    const f = (v: number) => sig(v, digits);
    if (distinct(f)) return f;
  }
  return base;
}

/** Two compared numbers as text that never look equal when they are not: distinctPair(0.0812, 0.0835) is ["0.0812", "0.0835"]. */
export function distinctPair(a: number, b: number, base: (v: number) => string = (v) => formatValue(v, "none")): [string, string] {
  const f = distinctFormatter([a, b], base);
  return [f(a), f(b)];
}
