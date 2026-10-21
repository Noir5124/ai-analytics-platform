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
  /** [earlier, later] period labels the delta compares (the last two complete periods). */
  delta_periods?: [string, string];
  /** Filled-in (imputed) cells among the columns used, within the rows backing the value. */
  imputed_values?: number;
  sparkline?: number[];
  period_labels?: string[];
  granularity?: string;
  /** The data's real last period is incomplete (it may have been left out of the sparkline). */
  last_period_partial?: boolean;
  /** The last point of `sparkline` is an incomplete period (drives the dashed segment and badge). */
  last_point_partial?: boolean;
  skipped_last_period?: boolean;
  target?: number;
  target_status?: "on_track" | "off_track";
  group?: KpiGroup;
}

export interface KpisPayload {
  kpis: Kpi[];
  time_column: string | null;
  granularity: string | null;
  /** Dates outside the valid range that were ignored for the time axis. */
  excluded_dates: number;
  warnings: string[];
}

export const getKpis = (results: Record<string, unknown> | undefined): KpisPayload | null => {
  const payload = results?.kpis as Partial<KpisPayload> | undefined;
  if (!payload || !Array.isArray(payload.kpis)) return null;
  return {
    kpis: payload.kpis,
    time_column: payload.time_column ?? null,
    granularity: payload.granularity ?? null,
    excluded_dates: payload.excluded_dates ?? 0,
    warnings: Array.isArray(payload.warnings) ? payload.warnings : [],
  };
};

export const isAvailable = (k: Kpi): boolean => k.status === "ok" && typeof k.value === "number";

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

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** Short name of a period label from the backend: "2024-09" -> "Sep", "2024-Q2" -> "Q2", "2024-01-08" -> "8 Jan". */
export function periodName(label: string): string {
  const m = /^(\d{4})-(\d{2})(?:-(\d{2}))?$/.exec(label);
  if (m) {
    const month = MONTHS[Number(m[2]) - 1];
    if (month) return m[3] ? `${Number(m[3])} ${month}` : month;
  }
  const q = /^\d{4}-(Q\d)$/.exec(label);
  if (q) return q[1];
  return label;
}

/** Long period name for tooltips: "2025-08" -> "Aug 2025", "2025-Q2" -> "Q2 2025", "2025-01-08" -> "8 Jan 2025". */
export function periodLabelLong(label: string): string {
  const m = /^(\d{4})-(\d{2})(?:-(\d{2}))?$/.exec(label);
  if (m) {
    const month = MONTHS[Number(m[2]) - 1];
    if (month) return `${m[3] ? `${Number(m[3])} ` : ""}${month} ${m[1]}`;
  }
  const q = /^(\d{4})-(Q\d)$/.exec(label);
  if (q) return `${q[2]} ${q[1]}`;
  return label;
}

/** The first three available KPIs become larger "hero" cards; the rest stay in the standard grid. */
export const HERO_COUNT = 3;
export function splitHeroes(kpis: Kpi[]): { heroes: Kpi[]; rest: Kpi[]; missing: Kpi[] } {
  const available = kpis.filter(isAvailable);
  return { heroes: available.slice(0, HERO_COUNT), rest: available.slice(HERO_COUNT), missing: kpis.filter((k) => !isAvailable(k)) };
}
