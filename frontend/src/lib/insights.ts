import type { ChartSpec } from "./charts";
import { formatValue } from "./format";

export interface InsightItem {
  label: string;
  value: number;
}

const OTHER = "Other";
const finite = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);

/** "4%", "12%", "4.2%": whole numbers from 10 up, one decimal below, trailing ".0" dropped. A share that is not
 *  exactly 100% or 0% never shows as such: 99.6 stays "99.6%" (cut, not rounded up) and 0.03 shows as "<0.1%". */
export function pctText(pct: number): string {
  const abs = Math.abs(pct);
  if (abs > 99 && abs < 100) return `${Number((Math.floor(abs * 10 + 1e-9) / 10).toFixed(1))}%`;
  if (abs > 0 && abs < 0.05) return "<0.1%";
  return `${abs >= 10 ? Math.round(abs) : Number(abs.toFixed(1))}%`;
}

const top = (items: InsightItem[]): InsightItem | null =>
  items
    .filter((i) => i.label !== OTHER && finite(i.value))
    .reduce<InsightItem | null>((best, i) => (best === null || i.value > best.value ? i : best), null);

/** "Electronics brings 48% of total revenue": the largest named group's share of an additive total. */
export function shareInsight(items: InsightItem[], measure: string): string | null {
  if (items.length < 2 || items.some((i) => !finite(i.value) || i.value < 0)) return null;
  const total = items.reduce((s, i) => s + i.value, 0);
  const best = top(items);
  if (!best || total <= 0 || best.value <= 0) return null;
  return `${best.label} brings ${pctText((best.value / total) * 100)} of ${measure.toLowerCase()}`;
}

/** "SUP-010 has the highest avg lead time (7.84), 4% above the overall value". Percent units compare in points. */
export function topVsReferenceInsight(
  items: InsightItem[],
  measure: string,
  unit: string | undefined,
  reference: number,
  referenceName: string,
): string | null {
  if (items.length < 2 || !finite(reference)) return null;
  const best = top(items);
  if (!best) return null;
  const head = `${best.label} has the highest ${measure.toLowerCase()} (${formatValue(best.value, unit)})`;
  const diff = best.value - reference;
  if (diff <= 0) return head;
  if (unit === "percent") return `${head}, ${Number(diff.toFixed(1))} pts above ${referenceName}`;
  if (reference <= 0) return head;
  return `${head}, ${pctText((diff / reference) * 100)} above ${referenceName}`;
}

/** "Up 12% from first to last period" (points for percent units). Needs two numbers and, for a relative change, a non-zero start. */
export function trendInsight(values: number[], unit?: string): string | null {
  if (values.length < 2 || values.some((v) => !finite(v))) return null;
  const first = values[0];
  const last = values[values.length - 1];
  if (unit === "percent") {
    const d = last - first;
    return Math.abs(d) < 0.05 ? "Flat from first to last period" : `${d > 0 ? "Up" : "Down"} ${Number(Math.abs(d).toFixed(1))} pts from first to last period`;
  }
  if (first === 0) return null;
  const pct = ((last - first) / Math.abs(first)) * 100;
  return Math.abs(pct) < 0.05 ? "Flat from first to last period" : `${pct > 0 ? "Up" : "Down"} ${pctText(pct)} from first to last period`;
}

const rowsOf = (spec: ChartSpec): InsightItem[] => {
  const key = spec.series[0]?.key ?? "value";
  return spec.data.filter((r) => finite(r[key])).map((r) => ({ label: String(r.label ?? ""), value: r[key] as number }));
};

/** One-line takeaway computed only from the chart's own data; null when there is not enough to say. */
export function insightFor(spec: ChartSpec): string | null {
  if (spec.series.length !== 1) return null;
  const measure = spec.series[0].label;
  switch (spec.type) {
    case "bar":
    case "hbar":
    case "lollipop": {
      const items = rowsOf(spec);
      if (items.length < 2) return null;
      const ref = spec.reference?.value ?? items.reduce((s, i) => s + i.value, 0) / items.length;
      return topVsReferenceInsight(items, measure, spec.unit, ref, "the average");
    }
    case "donut": {
      const text = shareInsight(rowsOf(spec), "the total");
      return text ? text.replace(" brings ", " makes up ") : null;
    }
    case "line":
    case "area": {
      const xKey = spec.x ?? "x";
      const partial = new Set(
        (spec.annotations ?? []).filter((a) => a.type === "partial_first_period" || a.type === "partial_last_period").map((a) => String(a.label)),
      );
      const key = spec.series[0].key;
      const values = spec.data.filter((r) => !partial.has(String(r[xKey]))).map((r) => r[key]);
      return values.every(finite) ? trendInsight(values as number[], spec.unit) : null;
    }
    default:
      return null;
  }
}
