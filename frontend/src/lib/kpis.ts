export type KpiDirection = "higher_is_better" | "lower_is_better" | "neutral";

export interface KpiGroup {
  by: string;
  items: { label: string; value: number }[];
}

export interface Kpi {
  id: string;
  label: string;
  description: string;
  unit: string;
  direction: KpiDirection;
  formula: string;
  status: "ok" | "unavailable";
  value?: number;
  columns_used?: string[];
  row_count?: number;
  reason?: string;
  delta?: number;
  delta_pct?: number;
  sparkline?: number[];
  period_labels?: string[];
  granularity?: string;
  last_period_partial?: boolean;
  skipped_last_period?: boolean;
  target?: number;
  target_status?: "on_track" | "off_track";
  group?: KpiGroup;
}

export interface KpisPayload {
  kpis: Kpi[];
  time_column: string | null;
  granularity: string | null;
}

export const getKpis = (results: Record<string, unknown> | undefined): KpisPayload | null => {
  const payload = results?.kpis as Partial<KpisPayload> | undefined;
  if (!payload || !Array.isArray(payload.kpis)) return null;
  return { kpis: payload.kpis, time_column: payload.time_column ?? null, granularity: payload.granularity ?? null };
};

export const isAvailable = (k: Kpi): boolean => k.status === "ok" && typeof k.value === "number";

/** Available KPIs first, each group keeping the template order. */
export const sortKpis = (kpis: Kpi[]): Kpi[] => [...kpis.filter(isAvailable), ...kpis.filter((k) => !isAvailable(k))];

export type DeltaTone = "good" | "bad" | "neutral";

export function deltaTone(direction: KpiDirection, delta: number): DeltaTone {
  if (delta === 0 || direction === "neutral") return "neutral";
  const up = delta > 0;
  return (direction === "higher_is_better") === up ? "good" : "bad";
}

/** Roles can fix a missing/ambiguous column; "not computable" reasons cannot be fixed there. */
export const needsRoleReview = (reason: string | undefined): boolean => /^(missing|ambiguous)/.test(reason ?? "");

const GRANULARITY_ADVERB: Record<string, string> = { week: "Weekly", month: "Monthly", quarter: "Quarterly" };
export const granularityAdverb = (g: string | null | undefined): string => (g ? (GRANULARITY_ADVERB[g] ?? g) : "");

export const roleLabel = (role: string): string => role.replace(/_/g, " ");
