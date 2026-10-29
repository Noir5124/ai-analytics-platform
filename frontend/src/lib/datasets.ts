import { ApiError, apiFetch, notifySessionExpired, refreshAccessToken } from "./api";
import { queryClient } from "./queryClient";
import { recentRunsKey } from "./runs";
import { getAccessToken } from "./tokenStore";

export type ColumnUsage = "kpi_role" | "measure" | "dimension" | "flag" | "time" | "excluded";

export interface ColumnProfile {
  type: string;
  role: string | null;
  usage: ColumnUsage;
  confidence: number;
  missing_pct: number;
  unique_count: number;
  sample_values: string[];
  source?: string;
}

export interface Capabilities {
  has_datetime: boolean;
  has_numeric_target: boolean;
  has_categorical_target: boolean;
  has_segments: boolean;
  min_rows_for_ml: boolean;
}

export interface DatasetProfile {
  columns: Record<string, ColumnProfile>;
  capabilities: Capabilities;
}

export interface Dataset {
  id: string;
  original_name: string;
  niches: string[];
  row_count: number;
  col_count: number;
  size_bytes: number;
  created_at: string;
  profile?: DatasetProfile;
}

export interface DatasetPreview {
  columns: string[];
  rows: unknown[][];
}

export const NICHES = [
  { id: "sales_retail", label: "Sales / Retail", description: "Revenue, orders, products and customers." },
  { id: "delivery_logistics", label: "Delivery Logistics", description: "Delivery times, routes and on-time rates." },
  { id: "hr_employee", label: "HR / Employee", description: "Headcount, salary, tenure and attrition." },
  { id: "finance", label: "Finance", description: "Income, costs, profit and cash flow." },
  { id: "marketing", label: "Marketing", description: "Campaigns, channels, spend and conversion." },
  { id: "healthcare_ops", label: "Healthcare Ops", description: "Patients, stays, diagnoses and capacity." },
  { id: "supply_chain", label: "Supply Chain / Inventory", description: "Stock levels, suppliers, lead times and stockouts." },
  { id: "other", label: "Other", description: "Any dataset; generic analysis only." },
] as const;

export function nicheLabel(id: string): string {
  return NICHES.find((n) => n.id === id)?.label ?? id;
}

const BASE = "/api/datasets";

function xhrUpload(file: File, niches: string[], onProgress?: (pct: number) => void): Promise<Dataset> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", BASE);
    xhr.withCredentials = true;
    const token = getAccessToken();
    if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress?.(Math.round((e.loaded / e.total) * 100));
    };
    xhr.onload = () => {
      let body: { code?: string; message?: string; details?: unknown } = {};
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        // non-JSON body
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        onProgress?.(100);
        resolve(body as unknown as Dataset);
      } else {
        reject(new ApiError(xhr.status, body.code ?? "unknown_error", body.message ?? "Upload failed", body.details ?? null));
      }
    };
    xhr.onerror = () => reject(new ApiError(0, "network_error", "Network error"));
    const form = new FormData();
    form.append("file", file);
    for (const n of niches) form.append("niches", n);
    xhr.send(form);
  });
}

export async function uploadDataset(
  file: File,
  niches: string[],
  onProgress?: (pct: number) => void,
): Promise<Dataset> {
  try {
    return await xhrUpload(file, niches, onProgress);
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      if (await refreshAccessToken()) return xhrUpload(file, niches, onProgress);
      notifySessionExpired();
    }
    throw err;
  }
}

export const listDatasets = () => apiFetch<Dataset[]>(BASE);
export const getDataset = (id: string) => apiFetch<Dataset>(`${BASE}/${id}`);
export const getPreview = (id: string) => apiFetch<DatasetPreview>(`${BASE}/${id}/preview`);
export const updateRoles = (id: string, overrides: Record<string, string | null>) =>
  apiFetch<Dataset>(`${BASE}/${id}/roles`, { method: "PATCH", body: JSON.stringify({ overrides }) });
/** Deleting data also deletes its runs server-side, so the sidebar's recent runs must refetch. */
const refreshRuns = () => queryClient.invalidateQueries({ queryKey: recentRunsKey });

export async function deleteDataset(id: string): Promise<void> {
  await apiFetch<void>(`${BASE}/${id}`, { method: "DELETE" });
  await refreshRuns();
}

export async function deleteAllDatasets(): Promise<void> {
  await apiFetch<void>(BASE, { method: "DELETE" });
  await refreshRuns();
}

export async function deleteAccount(password: string): Promise<void> {
  await apiFetch<void>("/api/auth/me", { method: "DELETE", body: JSON.stringify({ password }) });
  await refreshRuns();
}

export function uploadErrorMessage(err: unknown): string {
  if (err instanceof ApiError) {
    switch (err.code) {
      case "unsupported_type":
        return "Only CSV and Excel files are supported";
      case "file_too_large":
        return "File exceeds 50 MB";
      case "content_mismatch":
        return "File content doesn't match its extension";
      case "empty_dataset":
        return "The file has no data rows";
      case "parse_error":
        return "We couldn't read this file — check it's a valid CSV/Excel";
      case "invalid_niches":
        return "Pick between 1 and 3 niches (Other is used on its own)";
    }
  }
  return "Something went wrong. Please try again.";
}

/** Friendly copy for a failed role save (400 role_type_mismatch names the column, role and types). */
export interface RoleSuggestion {
  column: string;
  role: string;
  reason: string;
}

export const suggestRoles = (id: string) =>
  apiFetch<{ suggestions: RoleSuggestion[]; provider: string }>(`${BASE}/${id}/roles/suggest`, { method: "POST" });

export function rolesErrorMessage(err: unknown): string {
  if (err instanceof ApiError && err.code === "role_type_mismatch") {
    const d = err.details as { column?: string; role?: string; expected_type?: string; actual_type?: string } | null;
    if (d?.column && d.role && d.expected_type && d.actual_type) {
      return `${d.column} is ${d.actual_type}; ${d.role.replace(/_/g, " ")} needs a ${d.expected_type} column.`;
    }
  }
  return "Couldn't save roles. Please try again.";
}

export function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

export function relativeTime(iso: string, now: number = Date.now()): string {
  const diff = Math.max(0, now - new Date(iso).getTime());
  const m = Math.floor(diff / 60000);
  if (m < 1) return "just now";
  if (m < 60) return `${m} min ago`;
  const h = Math.floor(m / 60);
  if (h < 24) return `${h} h ago`;
  const d = Math.floor(h / 24);
  if (d < 30) return `${d} d ago`;
  return new Date(iso).toLocaleDateString();
}
