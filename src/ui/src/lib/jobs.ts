"use client";

import type { AnalyzeWithRetryResponse, JobEvent, JobStatus } from "@/hooks/useApi";
import type { AnalysisResult, PathDiagram } from "@/store";

const ACTIVE_JOBS_STORAGE_KEY = "analyx.active-jobs.v1";
export const ACTIVE_JOBS_EVENT = "analyx-active-jobs-changed";

export interface PersistedJob {
  job_id: string;
  job_type: string;
  status?: JobStatus;
  mode?: string;
  estimated_time_range?: string | null;
  progress_percent?: number;
  created_at?: string;
  updated_at?: string;
  started_at?: string | null;
  completed_at?: string | null;
  error_message?: string | null;
  local_created_at: number;
  latest_event?: Pick<JobEvent, "stage" | "message" | "progress_percent" | "timestamp">;
  paper_id?: string;
  paper_ids?: string[];
}

type StoredPayload = PersistedJob[];

function canUseStorage() {
  return typeof window !== "undefined" && typeof window.localStorage !== "undefined";
}

function emitActiveJobsChanged() {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent(ACTIVE_JOBS_EVENT));
  }
}

function readJobs(): StoredPayload {
  if (!canUseStorage()) return [];

  try {
    const raw = window.localStorage.getItem(ACTIVE_JOBS_STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as StoredPayload;
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function writeJobs(jobs: StoredPayload) {
  if (!canUseStorage()) return;
  window.localStorage.setItem(ACTIVE_JOBS_STORAGE_KEY, JSON.stringify(jobs.slice(0, 12)));
  emitActiveJobsChanged();
}

export function isTerminalJobStatus(status?: string | null): status is Exclude<
  JobStatus,
  "queued" | "running" | "partial_result_available"
> {
  return Boolean(
    status &&
      [
        "completed",
        "completed_with_warnings",
        "failed_recoverable",
        "failed",
        "cancelled",
      ].includes(status)
  );
}

export function saveActiveJob(job: Omit<PersistedJob, "local_created_at"> & { local_created_at?: number }) {
  const current = readJobs();
  const existing = current.find((entry) => entry.job_id === job.job_id);
  const next: PersistedJob = {
    ...existing,
    ...job,
    local_created_at: job.local_created_at ?? existing?.local_created_at ?? Date.now(),
  };

  if (existing && JSON.stringify(existing) === JSON.stringify(next)) {
    return;
  }

  const merged = [next, ...current.filter((entry) => entry.job_id !== job.job_id)].sort(
    (a, b) => (b.local_created_at ?? 0) - (a.local_created_at ?? 0)
  );
  writeJobs(merged);
}

export function removeActiveJob(jobId: string) {
  const filtered = readJobs().filter((entry) => entry.job_id !== jobId);
  writeJobs(filtered);
}

export function getActiveJobs() {
  return readJobs();
}

export function isAnalysisResultPayload(value: unknown): value is AnalysisResult {
  if (!value || typeof value !== "object") return false;
  const candidate = value as Partial<AnalysisResult>;
  return (
    typeof candidate.status === "string" &&
    typeof candidate.execution_time_ms === "number" &&
    typeof candidate.coefficients === "object" &&
    typeof candidate.p_values === "object" &&
    typeof candidate.fit_indices === "object"
  );
}

export function isAnalyzeWithRetryPayload(value: unknown): value is AnalyzeWithRetryResponse {
  if (!value || typeof value !== "object") return false;
  const candidate = value as Partial<AnalyzeWithRetryResponse>;
  return (
    typeof candidate.success === "boolean" &&
    typeof candidate.total_attempts === "number" &&
    Array.isArray(candidate.steps) &&
    isAnalysisResultPayload(candidate.final_result)
  );
}

type DiagramNode = PathDiagram["nodes"][number];
type DiagramEdge = PathDiagram["edges"][number];

export interface DiagramPayload {
  nodes: DiagramNode[];
  edges: DiagramEdge[];
  warning?: string;
}

export function isDiagramPayload(value: unknown): value is DiagramPayload {
  if (!value || typeof value !== "object") return false;
  const candidate = value as Partial<DiagramPayload>;
  return Array.isArray(candidate.nodes) && Array.isArray(candidate.edges);
}
