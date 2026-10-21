export type ChartType = "line" | "area" | "bar" | "hbar" | "stacked_bar" | "donut" | "histogram" | "box" | "scatter" | "heatmap";

export interface ChartSeries {
  key: string;
  label: string;
}

export interface ChartAnnotation {
  type: string;
  [key: string]: unknown;
}

export interface ChartSpec {
  id: string;
  type: ChartType | string;
  title: string;
  subtitle?: string;
  x?: string;
  y?: string;
  series: ChartSeries[];
  data: Record<string, unknown>[];
  unit?: string;
  annotations?: ChartAnnotation[];
  contains_points?: boolean;
}

export interface AnalyticsPayload {
  charts: ChartSpec[];
  summary: Record<string, unknown>;
  warnings: string[];
}

export const ANALYTICS_FEATURES = [
  { id: "trends", label: "Trends" },
  { id: "segments", label: "Segments" },
  { id: "top_bottom", label: "Top & bottom" },
  { id: "distributions", label: "Distributions" },
  { id: "correlations", label: "Correlations" },
] as const;

export const getAnalytics = (results: Record<string, unknown> | undefined, id: string): AnalyticsPayload | null => {
  const payload = results?.[id] as Partial<AnalyticsPayload> | undefined;
  if (!payload || !Array.isArray(payload.charts)) return null;
  return { charts: payload.charts, summary: payload.summary ?? {}, warnings: Array.isArray(payload.warnings) ? payload.warnings : [] };
};

/** Colour of the i-th series, from the theme-derived CSS variables. */
export function seriesColor(index: number): string {
  if (typeof document === "undefined") return "currentColor";
  const v = getComputedStyle(document.documentElement).getPropertyValue(`--chart-s${(index % 6) + 1}`).trim();
  return v || "currentColor";
}

export function themeVar(name: "chart-text" | "chart-ink" | "chart-on-fill"): string {
  if (typeof document === "undefined") return "currentColor";
  return getComputedStyle(document.documentElement).getPropertyValue(`--${name}`).trim() || "currentColor";
}

export const truncate = (s: string, max = 22): string => (s.length > max ? `${s.slice(0, max - 1)}…` : s);
