import { useQuery } from "@tanstack/react-query";
import { ApiError, apiFetch } from "./api";
import type { RunOptions } from "./predictions";
import { queryClient } from "./queryClient";

export type RunStatus = "queued" | "running" | "done" | "partial" | "failed";
export type StageStatus = "pending" | "running" | "done" | "failed";

export interface FeatureOut {
  id: string;
  label: string;
  description: string;
  group: string;
  available: boolean;
  supported: boolean;
  reason: string | null;
}

export interface RunSummary {
  id: string;
  dataset_id: string;
  dataset_name: string;
  niches: string[];
  status: RunStatus;
  progress: number;
  created_at: string;
  finished_at: string | null;
}

export interface StageOut {
  module: string;
  label: string;
  status: StageStatus;
}

export interface RunOut extends RunSummary {
  features: string[];
  current_stage: string | null;
  stages: StageOut[];
  error: string | null;
  stage_errors: Record<string, string>;
}

export type RunResults = Record<string, unknown>;

export const isActive = (status: RunStatus | undefined): boolean => status === "queued" || status === "running";
export const isFinished = (status: RunStatus | undefined): boolean => status === "done" || status === "partial";

export const recentRunsKey = ["runs", "recent"] as const;

export const getFeatures = (datasetId: string) => apiFetch<FeatureOut[]>(`/api/datasets/${datasetId}/features`);

export async function createRun(datasetId: string, features: string[], options: RunOptions = {}): Promise<RunOut> {
  const run = await apiFetch<RunOut>("/api/runs", {
    method: "POST",
    body: JSON.stringify({ dataset_id: datasetId, features, options }),
  });
  await queryClient.invalidateQueries({ queryKey: recentRunsKey });
  return run;
}

export const listRuns = (limit = 10) => apiFetch<RunSummary[]>(`/api/runs?limit=${limit}`);
export const getRun = (id: string) => apiFetch<RunOut>(`/api/runs/${id}`);
export const getRunResults = (id: string) => apiFetch<RunResults>(`/api/runs/${id}/results`);

export function useRun(id: string) {
  return useQuery({
    queryKey: ["runs", "detail", id],
    queryFn: () => getRun(id),
    refetchInterval: (q) => (isActive(q.state.data?.status) ? 2000 : false),
  });
}

export function useRecentRuns() {
  return useQuery({
    queryKey: recentRunsKey,
    queryFn: () => listRuns(10),
    refetchInterval: (q) => (q.state.data?.some((r) => isActive(r.status)) ? 5000 : 30000),
  });
}

export function useRunResults(id: string, enabled: boolean) {
  return useQuery({ queryKey: ["runs", "results", id], queryFn: () => getRunResults(id), enabled });
}

export function runErrorMessage(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.code === "feature_unavailable") return "Some selected analyses aren't available for this dataset. Adjust your selection.";
    if (err.code === "invalid_option") return err.message;
    if (err.code === "no_features") return "Select at least one analysis to run.";
  }
  return "Couldn't start the analysis. Please try again.";
}
