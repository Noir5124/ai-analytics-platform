import type { ChartSpec } from "./charts";
import { shareInsight, topVsReferenceInsight } from "./insights";
import { kpiCategory } from "./kpiVisual";
import { roleLabel } from "./kpis";
import type { Kpi } from "./kpis";

export type BreakdownKind = "donut" | "lollipop" | "bars";

export const DONUT_MAX_GROUPS = 6;

/** A formula made only of sum(...) terms adds up across groups, so a group's share of the total is meaningful. */
export const isAdditive = (formula: string): boolean => /^\s*sum\([^()]*\)(\s*[+-]\s*sum\([^()]*\))*\s*$/.test(formula);

const mean = (xs: number[]) => xs.reduce((a, b) => a + b, 0) / xs.length;

/** Chart form by data semantics: shares for additive totals (few groups), dots for averages and rates, ranked bars otherwise. */
export function breakdownKind(kpi: Pick<Kpi, "formula" | "group">): BreakdownKind {
  const items = kpi.group?.items ?? [];
  if (!isAdditive(kpi.formula)) return "lollipop";
  if (items.length <= DONUT_MAX_GROUPS && items.every((i) => i.value >= 0) && items.some((i) => i.value > 0)) return "donut";
  return "bars";
}

/** A KPI's per-group values as a chart. Sorted by value, so the order says nothing about "best". */
export function breakdownSpec(kpi: Kpi): ChartSpec | null {
  const items = kpi.group?.items ?? [];
  if (!kpi.group || items.length < 2) return null;
  const kind = breakdownKind(kpi);
  const base = {
    id: `kpi_group_${kpi.id}`,
    title: `${kpi.label} by ${roleLabel(kpi.group.by)}`,
    series: [{ key: "value", label: kpi.label }],
    data: items.map((i) => ({ label: i.label, value: i.value })),
    unit: kpi.unit,
    accent: kpiCategory(kpi),
    highlightTop: true,
  };
  if (kind === "donut") {
    return { ...base, type: "donut", subtitle: "Highest values first", centerTotal: true, insight: shareInsight(items, kpi.label) ?? undefined };
  }
  if (kind === "lollipop") {
    const reference = typeof kpi.value === "number" ? { value: kpi.value, label: "Overall" } : undefined;
    return {
      ...base,
      type: "lollipop",
      subtitle: "Highest values first",
      reference,
      insight: reference ? (topVsReferenceInsight(items, kpi.label, kpi.unit, reference.value, "the overall value") ?? undefined) : undefined,
    };
  }
  const avg = mean(items.map((i) => i.value));
  return {
    ...base,
    type: "hbar",
    subtitle: "Highest values first",
    gradient: true,
    reference: { value: avg, label: "Group average" },
    insight: topVsReferenceInsight(items, kpi.label, kpi.unit, avg, "the group average") ?? undefined,
  };
}
