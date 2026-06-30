import { useMutation } from "@tanstack/react-query";
import axios from "axios";
import { useStore } from "@/store";

const api = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000",
  timeout: 30000,
  headers: { "Content-Type": "application/json" },
});

export interface AnalysisRequestPayload {
  method: "pls_sem" | "cb_sem" | "descriptive";
  model_syntax: string;
  data_file_path: string;
  options?: Record<string, unknown>;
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
      api.post("/api/v1/analyze/with-retry", payload).then((r) => r.data as AnalyzeWithRetryResponse),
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
