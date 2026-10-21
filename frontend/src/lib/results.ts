export const DIMENSIONS = ["completeness", "validity", "uniqueness", "consistency", "timeliness"] as const;
export type Dimension = (typeof DIMENSIONS)[number];
export type Severity = "low" | "medium" | "high";

export interface QualityIssue {
  column: string;
  issue: string;
  count: number;
  pct: number;
  severity: Severity;
}

export interface QualityScores {
  overall: number | null;
  /** A dimension is absent when there was nothing to measure. */
  dimensions: Partial<Record<Dimension, number>>;
  issues: QualityIssue[];
  row_count: number;
  col_count: number;
}

export interface QualityPayload {
  before: QualityScores;
  /** null when the cleaning step failed: the data was only scored as-is. */
  after: QualityScores | null;
  delta: number | null;
  warnings?: string[];
}

export interface CleaningAction {
  action: string;
  column: string | null;
  rows_affected: number;
  detail: string;
}

export interface CleaningPayload {
  rows_before: number;
  rows_after: number;
  cols_before: number;
  cols_after: number;
  actions: CleaningAction[];
  dropped_columns: string[];
  added_columns: string[];
  summary: Record<string, number>;
}

export const DIMENSION_LABEL: Record<Dimension, string> = {
  completeness: "Completeness",
  validity: "Validity",
  uniqueness: "Uniqueness",
  consistency: "Consistency",
  timeliness: "Timeliness",
};

export const ACTION_LABEL: Record<string, string> = {
  trim_whitespace: "Trimmed extra whitespace",
  normalize_categories: "Standardised category spellings",
  coerce_type: "Converted to the correct data type",
  drop_duplicates: "Removed duplicate rows",
  impute_median: "Filled missing values (median)",
  impute_mode: "Filled missing values (most common)",
  add_missing_flag: "Added a missing-value flag column",
  drop_column: "Dropped column (too many missing)",
  report_missing_dates: "Reported missing dates (not filled)",
  flag_outliers: "Flagged outliers",
};

/** How much a cleaning step touched: dropping a column is counted in columns, the other steps in rows/cells. */
export function actionCount(cleaning: CleaningPayload, action: string, count: number): string {
  if (action !== "drop_column") return count.toLocaleString();
  const n = cleaning.actions.filter((a) => a.action === "drop_column").length;
  return `${n.toLocaleString()} ${n === 1 ? "column" : "columns"}`;
}

export const actionLabel = (action: string): string => ACTION_LABEL[action] ?? action.replace(/_/g, " ");

const SEVERITY_ORDER: Record<Severity, number> = { high: 0, medium: 1, low: 2 };

export const ISSUE_LABEL: Record<string, string> = {
  missing: "Missing values",
  invalid: "Invalid values",
  inconsistent: "Inconsistent spelling",
  outliers: "Outliers",
};
export const issueLabel = (issue: string): string => ISSUE_LABEL[issue] ?? issue;

/** Most severe first, then by share of rows affected. */
export const sortIssues = (issues: QualityIssue[]): QualityIssue[] =>
  [...issues].sort((a, b) => SEVERITY_ORDER[a.severity] - SEVERITY_ORDER[b.severity] || b.pct - a.pct);

export const getQuality = (results: Record<string, unknown> | undefined): QualityPayload | null =>
  (results?.quality as QualityPayload | undefined) ?? null;

export const getCleaning = (results: Record<string, unknown> | undefined): CleaningPayload | null =>
  (results?.cleaning as CleaningPayload | undefined) ?? null;

/** Reads a theme colour that index.css derives from the Tailwind theme (single source of hex values). */
export function chartColor(name: "primary" | "muted" | "success" | "warning" | "danger" | "frost"): string {
  if (typeof document === "undefined") return "currentColor";
  const v = getComputedStyle(document.documentElement).getPropertyValue(`--chart-${name}`).trim();
  return v || "currentColor";
}
