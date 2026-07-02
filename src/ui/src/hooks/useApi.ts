import { useMutation, useQuery } from "@tanstack/react-query";
import axios, { type AxiosProgressEvent } from "axios";
import { useStore } from "@/store";

export const api = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000",
  timeout: 10000,
});

export interface AnalysisRequestPayload {
  method: "pls_sem" | "cb_sem" | "descriptive";
  model_syntax: string;
  data_file_path: string;
  options?: Record<string, unknown>;
  model_option?: string;
}

export interface SyntaxValidationPayload {
  syntax: string;
}

export interface DiagramValidationPayload {
  nodes: { id: string; label: string; type: string }[];
  edges: { source_id: string; target_id: string; hypothesis_label: string }[];
}

export type AnalysisStatus = "success" | "error";

export interface AnalyzeWithRetryStep {
  attempt: number;
  result: {
    status: AnalysisStatus;
    coefficients: Record<string, number>;
    p_values: Record<string, number>;
    fit_indices: Record<string, number>;
    error_message: string | null;
    execution_time_ms: number;
  };
  suggestion?: {
    title: string;
    description: string;
    suggested_syntax_change: string;
    confidence: number;
  };
}

export interface AnalyzeWithRetryResponse {
  success: boolean;
  total_attempts: number;
  steps: AnalyzeWithRetryStep[];
  final_result: {
    status: AnalysisStatus;
    coefficients: Record<string, number>;
    p_values: Record<string, number>;
    fit_indices: Record<string, number>;
    error_message: string | null;
    execution_time_ms: number;
  };
  final_suggestion?: {
    title: string;
    description: string;
    suggested_syntax_change: string;
    confidence: number;
  };
}

export type JobStatus =
  | "queued"
  | "running"
  | "partial_result_available"
  | "completed"
  | "completed_with_warnings"
  | "failed_recoverable"
  | "failed"
  | "cancelled";

export interface JobInfo {
  job_id: string;
  job_type: string;
  status: JobStatus;
  progress_percent: number;
  mode: string;
  estimated_time_range?: string | null;
  created_at: string;
  updated_at: string;
  started_at?: string | null;
  completed_at?: string | null;
  error_message?: string | null;
}

export interface Job extends JobInfo {
  request_payload?: Record<string, unknown>;
  result_summary?: unknown;
  result_artifact_key?: string | null;
}

export interface JobEvent {
  id: number;
  job_id: string;
  timestamp: string;
  stage: string;
  message: string;
  progress_percent: number;
}

export interface JobAcceptedResponse {
  job_id: string;
  status: JobStatus;
  mode: string;
  estimated_time_range?: string | null;
  status_url: string;
}

export interface JobUploadAcceptedResponse extends JobAcceptedResponse {
  paper_id: string;
}

export interface JobResultResponse {
  job_id: string;
  status: JobStatus;
  progress_percent: number;
  result: unknown | null;
  artifact_key?: string | null;
}

export interface DatasetUploadResponse {
  dataset_id: string;
  filename: string;
  file_size_bytes: number;
  storage_backend: "r2" | "local";
  data_file_path: string;
  content_type: string;
  created_at: string;
}

export interface ModelOptionResponse {
  value: string;
  label: string;
  recommended_for: string[];
  is_default: boolean;
}

export interface UnifiedUploadResponsePaper {
  file_type: "paper";
  paper_id: string;
  job_id: string;
  filename: string;
  status: "queued";
  estimated_time_range?: string | null;
}

export interface UnifiedUploadResponseDataset extends DatasetUploadResponse {
  file_type: "dataset";
  status: "ready";
}

export type UnifiedUploadResponse =
  | UnifiedUploadResponsePaper
  | UnifiedUploadResponseDataset;

export function isTerminalJobStatus(status?: string | null): boolean {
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

function getJobPollInterval(status?: string | null) {
  return isTerminalJobStatus(status) ? false : 1500;
}

export function useAnalyze() {
  const setAnalysisResults = useStore((s) => s.setAnalysisResults);
  const setUIState = useStore((s) => s.setUIState);

  return useMutation({
    mutationFn: (payload: AnalysisRequestPayload) =>
      api.post("/api/v1/analyze", payload).then((r) => r.data),
    onMutate: () => {
      setUIState({ isAnalyzing: true });
    },
    onSuccess: (data) => {
      setAnalysisResults(data);
      setUIState({ isAnalyzing: false, activeView: "results" });
    },
    onError: (error: Error) => {
      setAnalysisResults({
        status: "error",
        coefficients: {},
        p_values: {},
        fit_indices: {},
        error_message: error.message || "Analysis failed",
        execution_time_ms: 0,
      });
      setUIState({ isAnalyzing: false, activeView: "results" });
    },
  });
}

export function useAnalyzeWithRetry() {
  const setAnalysisResults = useStore((s) => s.setAnalysisResults);
  const setUIState = useStore((s) => s.setUIState);
  const addChatMessage = useStore((s) => s.addChatMessage);

  return useMutation({
    mutationFn: (payload: {
      method: AnalysisRequestPayload["method"];
      model_syntax: string;
      data_file_path: string;
      max_retries?: number;
    }) =>
      api
        .post("/api/v1/analyze/with-retry", payload)
        .then((r) => r.data as AnalyzeWithRetryResponse),
    onMutate: () => {
      setUIState({ isAnalyzing: true });
    },
    onSuccess: (data: AnalyzeWithRetryResponse) => {
      setAnalysisResults(data.final_result);
      setUIState({ isAnalyzing: false, activeView: "results" });

      if (!data.success && data.final_suggestion) {
        addChatMessage({
          id: crypto.randomUUID(),
          role: "assistant",
          text: `Analysis failed after ${data.total_attempts} attempt(s). ${data.final_suggestion.description}`,
          timestamp: Date.now(),
          suggestion: {
            ...data.final_suggestion,
            attempt: data.total_attempts,
          },
        });
      }
    },
    onError: (error: Error) => {
      setAnalysisResults({
        status: "error",
        coefficients: {},
        p_values: {},
        fit_indices: {},
        error_message: error.message || "Analysis failed",
        execution_time_ms: 0,
      });
      setUIState({ isAnalyzing: false, activeView: "results" });
    },
  });
}

export function useCreateExtractDiagramJob() {
  return useMutation({
    mutationFn: (payload: { paper_ids: string[]; model_option?: string }) =>
      api
        .post("/api/v1/jobs/extract-diagram", payload)
        .then((r) => r.data as JobAcceptedResponse),
  });
}

export function useCreatePaperUploadJob() {
  return useMutation({
    mutationFn: (payload: { formData: FormData; timeoutMs?: number }) =>
      api
        .post("/api/v1/jobs/papers/upload", payload.formData, {
          headers: { "Content-Type": "multipart/form-data" },
          timeout: payload.timeoutMs,
        })
        .then((r) => r.data as JobUploadAcceptedResponse),
  });
}

export function useUploadDataset() {
  return useMutation({
    mutationFn: (payload: {
      formData: FormData;
      timeoutMs?: number;
      onUploadProgress?: (percent: number) => void;
    }) =>
      api
        .post("/api/v1/datasets/upload", payload.formData, {
          headers: { "Content-Type": "multipart/form-data" },
          timeout: payload.timeoutMs ?? 60000,
          onUploadProgress: (event: AxiosProgressEvent) => {
            const total = event.total ?? 0;
            if (total > 0 && payload.onUploadProgress) {
              payload.onUploadProgress(Math.round((event.loaded / total) * 100));
            }
          },
        })
        .then((r) => r.data as DatasetUploadResponse),
  });
}

export function useCreateAnalyzeJob() {
  const setUIState = useStore((s) => s.setUIState);

  return useMutation({
    mutationFn: (payload: AnalysisRequestPayload) =>
      api.post("/api/v1/jobs/analyze", payload).then((r) => r.data as JobAcceptedResponse),
    onMutate: () => {
      setUIState({ isAnalyzing: true });
    },
    onSettled: () => {
      setUIState({ isAnalyzing: false });
    },
  });
}

export function useCreateAnalyzeWithRetryJob() {
  const setUIState = useStore((s) => s.setUIState);

  return useMutation({
    mutationFn: (payload: {
      method: AnalysisRequestPayload["method"];
      model_syntax: string;
      data_file_path: string;
      options?: Record<string, unknown>;
      max_retries?: number;
      model_option?: string;
    }) =>
      api
        .post("/api/v1/jobs/analyze-with-retry", payload)
        .then((r) => r.data as JobAcceptedResponse),
    onMutate: () => {
      setUIState({ isAnalyzing: true });
    },
    onSettled: () => {
      setUIState({ isAnalyzing: false });
    },
  });
}

export function useUploadResearchFile() {
  return useMutation({
    mutationFn: (payload: {
      formData: FormData;
      timeoutMs?: number;
      onUploadProgress?: (percent: number) => void;
    }) =>
      api
        .post("/api/v1/files/upload", payload.formData, {
          headers: { "Content-Type": "multipart/form-data" },
          timeout: payload.timeoutMs ?? 60000,
          onUploadProgress: (event: AxiosProgressEvent) => {
            const total = event.total ?? 0;
            if (total > 0 && payload.onUploadProgress) {
              payload.onUploadProgress(Math.round((event.loaded / total) * 100));
            }
          },
        })
        .then((r) => r.data as UnifiedUploadResponse),
  });
}

export function useModelOptions() {
  return useQuery({
    queryKey: ["model-options"],
    queryFn: () =>
      api.get("/api/v1/models/options").then((r) => r.data as ModelOptionResponse[]),
    staleTime: 5 * 60 * 1000,
  });
}

export function useJob(jobId?: string | null) {
  return useQuery({
    queryKey: ["job", jobId],
    queryFn: () => api.get(`/api/v1/jobs/${jobId}`).then((r) => r.data as Job),
    enabled: Boolean(jobId),
    refetchInterval: (query) => getJobPollInterval((query.state.data as Job | undefined)?.status),
  });
}

export function useJobEvents(jobId?: string | null, status?: string | null) {
  return useQuery({
    queryKey: ["job-events", jobId],
    queryFn: () =>
      api.get(`/api/v1/jobs/${jobId}/events`).then((r) => r.data as JobEvent[]),
    enabled: Boolean(jobId),
    refetchInterval: getJobPollInterval(status),
  });
}

export function useJobResult(jobId?: string | null, status?: string | null) {
  return useQuery({
    queryKey: ["job-result", jobId],
    queryFn: () =>
      api.get(`/api/v1/jobs/${jobId}/result`).then((r) => r.data as JobResultResponse),
    enabled: Boolean(jobId),
    refetchInterval: getJobPollInterval(status),
  });
}

export function useCancelJob() {
  return useMutation({
    mutationFn: (jobId: string) =>
      api.post(`/api/v1/jobs/${jobId}/cancel`).then((r) => r.data as { job_id: string; cancelled: boolean }),
  });
}

export function useValidateSyntax() {
  return useMutation({
    mutationFn: (payload: SyntaxValidationPayload) =>
      api.post("/api/v1/validate-syntax", payload).then((r) => r.data),
  });
}

export function useValidateDiagram() {
  return useMutation({
    mutationFn: (payload: DiagramValidationPayload) =>
      api.post("/api/v1/diagram/validate", payload).then((r) => r.data),
  });
}
